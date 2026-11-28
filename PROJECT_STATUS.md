# Project status

## Implemented and exercised

- React workspace with role-sensitive navigation, persistent themes, findings, rules, governance and reporting.
- PostgreSQL and SQLite migrations, Argon2id authentication, rotating cookie sessions and tenant-scoped access.
- CSV and XLSX inspection, column mapping, validation, archived uploads and immutable run snapshots.
- Four IMS-confirmed demonstration rules, two labeled provisional starters, four original rules, custom formulas, version history, simulation and reruns.
- Isolation Forest and Local Outlier Factor inference, robust statistical detection, explained review priority and deduplicated exposure.
- Employee and department analysis, period comparisons, forecast backtests, policy documents and local knowledge search.
- Independent correction approval, corrected payroll workbooks, audit events, notifications and report exports.
- Actual local Ollama tool selection and rule drafting, grounded payroll answers, persisted evidence and enforced simulation before draft publication.
- Fictional demo data, sample reports, real screenshots, technical presentation and draft submission PDF.

## Verification

The live demo uses a workspace-local PostgreSQL cluster, in-process analysis and Ollama. Thirty-one backend tests, four frontend component tests and three PostgreSQL-backed Playwright scenarios passed. Ruff, ESLint and the production frontend build passed. The fictional 300-row benchmark found all 48 planted rows with zero false positives. PostgreSQL-backed benchmarks completed at up to 10,000 rows.

See [Testing results](docs/TESTING_RESULTS.md) for measured outcomes, [Demo](docs/DEMO.md) for the browser workflow and [Known limitations](docs/KNOWN_LIMITATIONS.md) for operational boundaries.

## Pending external inputs and coverage

- The official IMS workbook and exact definitions for two starter rules remain unavailable.
- Docker image startup and live Redis/Celery dispatch require a Docker-enabled host or a provisioned broker. The Compose definitions passed structural checks.
- Further enterprise deployment controls, data retention policies, multiple tenant memberships and expanded agent tooling are tracked in the limitations document.
