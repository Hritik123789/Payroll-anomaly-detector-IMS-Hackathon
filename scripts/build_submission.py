import json
from pathlib import Path
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import Image, PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"


def build() -> Path:
    target = DOCS / "HACKATHON_SUBMISSION.pdf"
    styles = getSampleStyleSheet()
    styles.add(ParagraphStyle(name="Brand", parent=styles["Heading3"], textColor=colors.HexColor("#2866e8"),
                              spaceAfter=12))
    styles["Title"].textColor = colors.HexColor("#14233d")
    styles["Heading2"].textColor = colors.HexColor("#173b74")
    styles["BodyText"].leading = 15
    results = json.loads((ROOT / "data" / "evaluation.json").read_text(encoding="utf-8"))
    story = [Paragraph("IMS HACKATHON 2026  /  NUCLEII  /  NUC-05", styles["Brand"]),
             Paragraph("PayGuard AI", styles["Title"]),
             Paragraph("Intelligent Payroll Auditing, Anomaly Detection and Financial Risk Management Platform", styles["Heading2"]),
             Paragraph("Detect Errors. Explain Risks. Prevent Financial Losses.", styles["BodyText"]), Spacer(1, 16)]
    source = (DOCS / "HACKATHON_SUBMISSION.md").read_text(encoding="utf-8")
    sections = source.split("## ")
    for section in sections:
        if "\n" not in section:
            continue
        title, body = section.split("\n", 1)
        if title not in {"Problem understanding and business value", "Solution and architecture", "Payroll processing and detection",
                         "Governance and privacy", "Development-tool disclosure"}:
            continue
        story.append(Paragraph(escape(title), styles["Heading2"]))
        line = body.strip().splitlines()[0]
        import re
        cleaned = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", line)
        story.append(Paragraph(escape(cleaned), styles["BodyText"]))
    story.extend([PageBreak(), Paragraph("Measured synthetic evaluation", styles["Heading2"]),
                  Paragraph(escape(results["dataset"]), styles["BodyText"]), Spacer(1, 12)])
    values = [["Detector", "TP", "FP", "FN", "Precision", "Recall", "F1"]]
    values += [[r["mode"], r["true_positives"], r["false_positives"], r["false_negatives"],
                f"{r['precision']:.2f}%", f"{r['recall']:.2f}%", f"{r['f1']:.2f}%"] for r in results["candidates"]]
    story.append(styled_grid(values, [146, 36, 36, 36, 66, 61, 61]))
    story.append(Spacer(1, 10))
    story.append(Paragraph("The evaluation uses fictional payroll and known planted rows. See the repository for held-out data, raw measurements and source code.", styles["BodyText"]))
    story.extend([Paragraph("Single-machine processing times", styles["Heading2"]),
                  styled_grid([["Records", "Parse and normalize", "Rules and inference", "Events"],
                              *[[row["records"], str(row["parse_and_normalize_ms"]) + " ms",
                                 str(row["inference_and_rules_ms"]) + " ms", row["findings"]] for row in results["performance"]]],
                              [90, 120, 125, 85])])
    local_evidence = ROOT / "data" / "local-ai-smoke.json"
    if local_evidence.exists():
        live = json.loads(local_evidence.read_text(encoding="utf-8"))
        story.extend([Paragraph("Live local inference", styles["Heading2"]),
                      Paragraph(
                          escape(f"Ollama ran {live['model']} on CPU. Its selected payroll summary tool returned "
                                 f"{live['chat']['anomaly_events']} anomaly events on the verified PostgreSQL rerun. "
                                 "The overtime draft stayed inactive and required simulation before publication."),
                          styles["BodyText"],
                      )])
    from PIL import Image as PillowImage
    for filename, title in (("executive-dashboard.png", "Executive dashboard"), ("anomaly-explorer.png", "Findings and severity filters"),
                            ("rule-builder.png", "Visual Rule Builder"), ("rule-simulator.png", "Rule simulation")):
        path = DOCS / "screenshots" / filename
        if path.exists():
            with PillowImage.open(path) as sample:
                width, height = sample.size
            image_width, image_height = min(6.75 * inch, width), min(8 * inch, height)
            factor = min(image_width / width, image_height / height)
            story.extend([PageBreak(), Paragraph(title, styles["Heading2"]), Image(str(path), width * factor, height * factor)])
    doc = SimpleDocTemplate(str(target), title="PayGuard AI | IMS Hackathon 2026", author="PayGuard AI",
                            leftMargin=44, rightMargin=44, topMargin=42, bottomMargin=45)
    doc.build(story, onFirstPage=footer, onLaterPages=footer)
    return target


def styled_grid(values, widths):
    table = Table(values, colWidths=widths, repeatRows=1)
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#143566")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.HexColor("#eef4fc"), colors.white]),
        ("FONT", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
        ("TOPPADDING", (0, 0), (-1, -1), 8),
    ]))
    return table


def footer(canvas, doc):
    canvas.setFillColor(colors.HexColor("#56677f"))
    canvas.setFont("Helvetica", 9)
    canvas.drawString(44, 24, "PAYGUARD AI  /  IMS HACKATHON 2026")
    canvas.drawRightString(doc.pagesize[0] - 44, 24, str(doc.page))


if __name__ == "__main__":
    print(build())
