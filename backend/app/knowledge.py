import io
import re
from datetime import date
from pathlib import PurePath
from zipfile import ZipFile

from defusedxml.ElementTree import fromstring
from fastapi import APIRouter, Form, HTTPException, Request, UploadFile
from pypdf import PdfReader
from sklearn.feature_extraction.text import TfidfVectorizer
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from .models import KnowledgeChunk, KnowledgeDocument, uid
from .payroll import clean_filename
from .security import DB, GOVERN, Actor, audit, limit, owned, permit

router = APIRouter(prefix="/knowledge", tags=["Knowledge"])
MAX_POLICY_BYTES = 4 * 1024 * 1024
WORD_NS = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"


def extract(filename: str, raw: bytes):
    suffix = PurePath(filename).suffix.lower()
    try:
        if suffix == ".txt" and b"\x00" not in raw:
            return [("Text", raw.decode("utf-8-sig"))]
        if suffix == ".pdf" and raw.startswith(b"%PDF"):
            reader = PdfReader(io.BytesIO(raw), strict=True)
            if reader.is_encrypted or len(reader.pages) > 80:
                raise ValueError("Choose an unencrypted policy document with at most 80 PDF pages")
            return [(f"Page {index}", page.extract_text() or "") for index, page in enumerate(reader.pages, 1)]
        if suffix == ".docx" and raw.startswith(b"PK"):
            with ZipFile(io.BytesIO(raw)) as package:
                members = package.infolist()
                if len(members) > 500 or sum(item.file_size for item in members) > 20 * 1024 * 1024:
                    raise ValueError("Document expands beyond supported limits")
                if any("vbaproject" in item.filename.casefold() for item in members):
                    raise ValueError("Macro-enabled policy documents are unavailable")
                body = fromstring(package.read("word/document.xml"))
                paragraphs = [
                    "".join(t.text or "" for t in node.iter(WORD_NS + "t")) for node in body.iter(WORD_NS + "p")
                ]
                return [("Document body", "\n".join(paragraphs))]
    except ValueError:
        raise
    except Exception as exc:
        raise ValueError("The policy document could not be read") from exc
    raise ValueError("Choose a PDF, DOCX or UTF-8 text policy document")


def partition(sections):
    count = 0
    for section, text in sections:
        words = re.split(r"\s+", text.strip())
        if not any(words):
            continue
        for start in range(0, len(words), 165):
            excerpt = " ".join(words[start : start + 190])[:2500]
            if len(excerpt) >= 12:
                yield section, count, excerpt
                count += 1
            if count >= 220:
                raise ValueError("Policy exceeds the supported text limit")


def retrieval(db, org_id, question, period=None):
    scope = select(KnowledgeDocument).where(KnowledgeDocument.org_id == org_id)
    if period:
        day = period + "-31"
        scope = scope.where((KnowledgeDocument.effective <= day) | KnowledgeDocument.effective.is_(None))
    latest_subquery = (
        scope.with_only_columns(KnowledgeDocument.name, func.max(KnowledgeDocument.version).label("version"))
        .group_by(KnowledgeDocument.name)
        .subquery()
    )
    query = (
        select(KnowledgeChunk, KnowledgeDocument)
        .join(KnowledgeDocument, KnowledgeDocument.id == KnowledgeChunk.document_id)
        .join(
            latest_subquery,
            (latest_subquery.c.name == KnowledgeDocument.name)
            & (latest_subquery.c.version == KnowledgeDocument.version),
        )
        .where(KnowledgeDocument.org_id == org_id, KnowledgeChunk.org_id == org_id)
        .order_by(KnowledgeChunk.created_at.desc(), KnowledgeChunk.position)
        .limit(1600)
    )
    rows = list(db.execute(query))
    if not rows:
        return []
    try:
        matrix = TfidfVectorizer(stop_words="english", ngram_range=(1, 2), max_features=20000).fit_transform(
            [chunk.body for chunk, _ in rows] + [question]
        )
    except ValueError:
        return []
    scores = (matrix[:-1] @ matrix[-1].T).toarray().flatten()
    picks = sorted(enumerate(scores), key=lambda item: -item[1])
    return [
        {
            "id": document.id,
            "label": document.name,
            "version": document.version,
            "section": chunk.section,
            "text": chunk.body,
            "score": round(float(score), 3),
            "path": "/knowledge",
        }
        for (index, score) in picks[:5]
        if score >= 0.05
        for chunk, document in [rows[index]]
    ]


@router.get("/documents")
def documents(user: Actor, db: DB):
    rows = db.scalars(
        select(KnowledgeDocument)
        .where(KnowledgeDocument.org_id == user.org_id)
        .order_by(KnowledgeDocument.name, KnowledgeDocument.version.desc())
        .limit(150)
    )
    return [
        {
            "id": row.id,
            "name": row.name,
            "version": row.version,
            "filename": row.filename,
            "effective": row.effective,
            "created_at": row.created_at,
        }
        for row in rows
    ]


@router.post("/documents", status_code=201)
def upload_document(
    request: Request, user: Actor, db: DB, file: UploadFile, name: str = Form(...), effective: str = Form("")
):
    permit(user, GOVERN)
    limit(f"knowledge:{user.id}", 15, 60)
    name = name.strip()
    if not 3 <= len(name) <= 160:
        raise HTTPException(422, "Policy title must contain 3–160 characters")
    if effective:
        effective = date.fromisoformat(effective).isoformat()
    raw = file.file.read(MAX_POLICY_BYTES + 1)
    if len(raw) > MAX_POLICY_BYTES:
        raise HTTPException(413, "The policy document exceeds 4 MB")
    filename = clean_filename(file.filename or "")
    parts = list(partition(extract(filename, raw)))
    if not parts:
        raise HTTPException(422, "No readable text was found in the document")
    version = (
        db.scalar(
            select(func.max(KnowledgeDocument.version)).where(
                KnowledgeDocument.org_id == user.org_id, KnowledgeDocument.name == name
            )
        )
        or 0
    )
    item = KnowledgeDocument(
        id=uid(),
        org_id=user.org_id,
        author_id=user.id,
        name=name,
        filename=filename,
        version=version + 1,
        effective=effective or None,
    )
    db.add(item)
    try:
        db.flush()
        db.add_all(
            [
                KnowledgeChunk(org_id=user.org_id, document_id=item.id, section=section, position=pos, body=text)
                for section, pos, text in parts
            ]
        )
        audit(
            db,
            user,
            request,
            "knowledge.document_added",
            "knowledge",
            item.id,
            version=item.version,
            chunks=len(parts),
        )
        db.commit()
    except IntegrityError as exc:
        raise HTTPException(409, "Another version was just uploaded. Try again.") from exc
    return {"id": item.id, "version": item.version, "chunks": len(parts)}


@router.get("/search")
def search(q: str, user: Actor, db: DB):
    if not 3 <= len(q) <= 300:
        raise HTTPException(422, "Search using 3–300 characters")
    return {"matches": retrieval(db, user.org_id, q)}


@router.post("/documents/{document_id}/remove")
def remove_document(document_id: str, request: Request, user: Actor, db: DB):
    permit(user, GOVERN)
    item = owned(db, KnowledgeDocument, user, document_id, lock=True)
    audit(db, user, request, "knowledge.document_removed", "knowledge", item.id, version=item.version)
    db.delete(item)
    db.commit()
    return {"ok": True}
