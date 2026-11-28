# PayGuard AI

**Intelligent Payroll Auditing, Anomaly Detection and Financial Risk Management Platform**

IMS Hackathon 2026 · Nucleii · NUC-05 Payroll Anomaly Detector

## Problem understanding and business value

Payroll teams must review hundreds of employee rows before release. Source spreadsheets differ by organization and month. PayGuard turns a workbook into a versioned audit workflow with mapped inputs, explainable findings, configurable controls and independently approved correction exports. Financial exposure helps reviewers prioritize the checks that affect recorded pay.

## Solution and architecture

React serves the dashboard and rule editor. FastAPI exposes versioned contracts and role checks. SQLAlchemy and Alembic manage PostgreSQL and a local SQLite development profile. Redis and Celery are included in the Compose deployment. Analysis combines versioned constraints, cohort statistics and two unsupervised estimators. Local Ollama can select tools and draft controls through a bounded LangGraph flow. [Architecture](ARCHITECTURE.md) · [Database schema](DATABASE_SCHEMA.md)

## Payroll processing and detection

The import flow validates source content, preserves invalid rows, and maps recognized aliases to a canonical schema. The rule engine evaluates a validated expression tree with conditional applicability, formula operands and explicit missing-data outcomes. Analysis snapshots the rule versions, scores valid records with statistical and ML evidence, and keeps source-row calculations available for review. Exact monetary calculations use Decimal. The exposure model applies component precedence and identifies unquantified findings separately.

## Governance and privacy

Organization-scoped queries and role checks govern payroll access. The API sets HTTP-only access and rotating refresh cookies, verifies state-changing requests, and hashes passwords with Argon2id. Correction decisions require an independent reviewer. Accessible reports and evidence are rendered locally. Ollama connections target trusted local addresses. Audit logs record actions without payroll values or model prompts. See the [limitations](KNOWN_LIMITATIONS.md) for deployment boundaries and pending verification.

## Official requirement traceability

| NUC-05 requirement | Implemented feature and source | Workspace surface | Verification |
| --- | --- | --- | --- |
| Accept CSV and XLSX | `backend/app/payroll.py` parses file bytes and worksheets | Payroll Upload | CSV workflow and XLSX unit checks |
| Process about 300 rows | `backend/app/runs.py` creates and analyzes a snapshot | Payroll Runs | Fictional integration and browser run |
| Verify columns and types | `normalize` validates mapped fields and values | Column mapping, Validation | Mapping and numeric tests |
| Identify missing columns, blank rows and incorrect values | Structural issues stay on source rows | Validation, Anomaly Explorer | Blank, duplicate and bad-period test |
| Six starter rules | Four confirmed IMS rules and two labeled provisional rules in `catalog` | Rule Manager | Catalog and detector tests |
| Four original rules | Duplicate, overtime reconciliation, deduction share and historical increase | Rule Manager | Planted synthetic workflow |
| Configurable rule storage | Typed JSON rule definitions and immutable versions | Rule Manager | Integration version assertions |
| Add, edit and disable without code | Visual tree and lifecycle routes | Visual Rule Builder | API and browser workflow |
| Rerun with current rules | New run references the selected snapshot | Payroll Runs | API and browser rerun |
| Show violated rule, actual, expected and severity | Findings and per-rule evidence | Anomaly Explorer | API and browser evidence |
| Filter, sort and search | Database filters, ordering and pagination | Anomaly Explorer | Browser filtering and API assertions |
| Show totals, clean and flagged rows, rules and common errors | Run summaries and rule outcomes | Executive Dashboard, Model Intelligence | API metrics and captured dashboard |
| Export findings and explanations to Excel | OpenPyXL audit export | Audit Reports | Workbook integration and browser downloads |
| Find planted anomalies while limiting false positives | Held-out synthetic benchmark | Model Intelligence | [Measured evaluation](../data/evaluation.json) |

The remaining official starter definitions were unavailable for this implementation. The demo uses configurable payroll policies. [IMS problem statements](https://hackathon2026.imsplgroup.com/problems.html#NUC)

## Evaluation and performance

Evaluation compares rule and validation coverage, robust statistics, Isolation Forest, Local Outlier Factor and the combined detector. The benchmark holds the prior period out for inference reference, keeps labels separate and measures row-level outcomes. [Testing results](TESTING_RESULTS.md) · [Raw evaluation](../data/evaluation.json)

## Screenshots and presentation

- [Executive dashboard](screenshots/executive-dashboard.png)
- [Anomaly Explorer](screenshots/anomaly-explorer.png)
- [Visual Rule Builder](screenshots/rule-builder.png)
- [Rule Simulator](screenshots/rule-simulator.png)
- [Live Ollama payroll answer](screenshots/copilot-live.png)
- [Seven-minute demo](DEMO.md) and [technical question bank](TECHNICAL_PRESENTATION.md)
- [Executive audit report](demo-reports/executive.pdf) and [approved correction export](demo-reports/corrected.xlsx)

## Setup and dependencies

See the [setup guide](../README.md). Major open-source dependencies include React, Vite, TanStack Query, TanStack Table, Recharts, Tailwind CSS, FastAPI, SQLAlchemy, Alembic, NumPy, scikit-learn, Celery, LangGraph, OpenPyXL, ReportLab and Ollama.

## Development-tool disclosure

Codex and generative AI development tools assisted with the design, implementation, debugging and documentation. The fictional data generator, evaluation script, test suites and recorded browser workflows produced the evidence reported here.
