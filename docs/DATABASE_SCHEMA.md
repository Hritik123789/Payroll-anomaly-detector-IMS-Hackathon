# Database schema

The initial migration establishes tenant memberships through each user's organization foreign key. Five roles use a closed application vocabulary. A second migration adds original binary uploads, per-row rule outcomes, investigation notes, knowledge excerpts and saved Copilot conversations. Each run has its own source-row collection and retains the rules and parameters selected for analysis.

```mermaid
erDiagram
  ORGANIZATIONS ||--o{ USERS : authorizes
  USERS ||--o{ LOGIN_SESSIONS : holds
  ORGANIZATIONS ||--o{ PAYROLL_IMPORTS : owns
  ORGANIZATIONS ||--o{ MAPPING_PROFILES : configures
  PAYROLL_IMPORTS ||--o{ PAYROLL_RUNS : provides
  PAYROLL_RUNS ||--o{ PAYROLL_ROWS : snapshots
  PAYROLL_RUNS ||--o{ ANOMALIES : detects
  PAYROLL_ROWS ||--o{ ANOMALIES : supports
  ORGANIZATIONS ||--o{ RULES : configures
  RULES ||--o{ RULE_VERSIONS : has
  ANOMALIES ||--o{ INVESTIGATION_NOTES : documents
  ANOMALIES ||--o{ CORRECTIONS : receives
  PAYROLL_RUNS ||--o{ SIMULATIONS : evaluates
  ORGANIZATIONS ||--o{ AUDIT_EVENTS : records
  ORGANIZATIONS ||--o{ NOTIFICATIONS : receives
  NOTIFICATIONS ||--o{ NOTIFICATION_READS : acknowledges
  ORGANIZATIONS ||--o{ KNOWLEDGE_DOCUMENTS : owns
  KNOWLEDGE_DOCUMENTS ||--o{ KNOWLEDGE_CHUNKS : indexes
  USERS ||--o{ AI_CONVERSATIONS : owns
  PAYROLL_RUNS ||--o{ AI_CONVERSATIONS : grounds
  AI_CONVERSATIONS ||--o{ AI_MESSAGES : stores
```

Core relations are normalized. Variable payroll columns, validation issues, rule expressions and evidence are stored as typed JSON snapshots. Identifiers for employees and departments come from the imported workbook and are period-scoped. The schema stores money deltas as NUMERIC and source money as exact decimal strings. Nullable archived bytes accommodate existing imports created before the second migration.

Unique constraints protect rule sequences, document versions, source row positions, refresh digests and mapping profile names. Indexed organization, run, employee, severity and version keys support scoped lookups. Audit events are application append-only. Every recorded time is UTC. The browser localizes dates for display.
