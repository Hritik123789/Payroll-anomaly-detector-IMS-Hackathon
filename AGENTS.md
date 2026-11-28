# PayGuard AI engineering guide

- Keep the React client in `frontend`, the FastAPI and SQLAlchemy application in `backend`, and deployment and evidence at the repository root and in `docs`.
- Run `python -m alembic upgrade head`, `python -m pytest`, and `python -m ruff check .` from `backend`. Run `npm ci`, `npm run build`, `npm run lint`, and `npm test` from `frontend`.
- Keep authoritative money as Decimal in Python and exact decimal strings at the API boundary. Use floats only for chart display and model inference.
- Scope every query by the authenticated organization. Preserve immutable source rows, approval separation, published rule versions, and historical results.
- Never execute user-supplied rule code or spreadsheet formulas. Keep AI tools read-only, allowlisted, scoped, and local. Keep secrets and payroll data out of Git and logs.
- Add regression tests for changed financial and authorization behavior. Use fictional fixtures. Update implementation status and verification evidence when a feature changes.
- Verify the normal UI and API paths, migrations, tests and build before marking a feature complete. Record any missing service or unverified path in the status and testing documents.
