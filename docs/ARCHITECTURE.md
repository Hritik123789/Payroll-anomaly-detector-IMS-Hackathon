# Architecture

```mermaid
flowchart LR
  UI[React workspace] --> API[FastAPI v1]
  API --> ING[Payroll ingestion]
  ING --> DB[(SQLAlchemy database)]
  API --> JOB[Analysis job]
  JOB --> RULE[Versioned rule evaluator]
  JOB --> ML[Cohort and ML detectors]
  JOB --> DB
  API --> AGENT[Authorized LangGraph tools]
  AGENT --> LOCAL[Local Ollama]
  AGENT --> DB
  API --> EXPORT[Excel and PDF generator]
```

The browser uses a same-origin API. The application persists imports, rule versions, runs and governance records within a tenant. A completed run references its source data and rule evidence. A correction adds a reviewed overlay to the export. The development profile can use SQLite. PostgreSQL is the primary Compose database.
