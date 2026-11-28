# Technical presentation

## Architecture

```mermaid
flowchart LR
  UI[React dashboard] --> API[FastAPI and access controls]
  API --> PG[(PostgreSQL)]
  API --> Queue[(Redis)]
  Queue --> Worker[Celery worker]
  Worker --> Detector[Rules and ML]
  Detector --> PG
  API --> Ollama[Local Ollama]
```

## Import pipeline

```mermaid
flowchart LR
  File[CSV or XLSX] --> Parse[Inspect and preview]
  Parse --> Map[Suggest and confirm mapping]
  Map --> Validate[Separate invalid rows]
  Validate --> Snapshot[Store source snapshot]
  Snapshot --> Analyze[Analyze a versioned run]
  Analyze --> Review[Investigate and export]
```

## Rule workflow

```mermaid
flowchart LR
  Graph[No-code rule tree] --> Validate[Validate allowed operators]
  Validate --> Draft[Save draft version]
  Draft --> Compare[Simulate against existing run]
  Compare --> Publish[Publish selected version]
  Publish --> Rerun[Analyze a new run snapshot]
```

## Hybrid detection

```mermaid
flowchart LR
  Rows[Normalized payroll] --> Rules[Deterministic constraints]
  Rows --> Features[Normalized historical and peer features]
  Features --> Stats[IQR and robust Z]
  Features --> Forest[Isolation Forest]
  Features --> LOF[Local Outlier Factor]
  Rules --> Review[Record priority and evidence]
  Stats --> Review
  Forest --> Review
  LOF --> Review
```

## Copilot workflow

```mermaid
flowchart LR
  Question --> Scope[Authorize tenant and run]
  Scope --> Plan[Local intent or built-in mapping]
  Plan --> Tool[Validate and invoke scoped tool]
  Tool --> Evidence[Render numbers and sources]
  Evidence --> Audit[Record action]
```

## Correction workflow

```mermaid
flowchart LR
  Finding --> Preview[Preview adjustment]
  Preview --> Pending[Manager proposes]
  Pending --> Reviewer[Independent reviewer]
  Reviewer --> Approved
  Reviewer --> Rejected
  Approved --> Export[Apply overlay in export]
```

The database entity diagram is in [Database schema](DATABASE_SCHEMA.md).

## Likely judge questions

| Question | Answer |
| --- | --- |
| 1. Why payroll anomaly detection? | A monthly payroll spreadsheet requires repeatable checks, clear reviewer evidence and controls that change without code. |
| 2. What does the product prevent? | It surfaces discrepancies before disbursement and routes suspected adjustments to an independent reviewer. |
| 3. What is configurable? | Thresholds, formulas, applicability, severity, active versions, currency and column aliases are tenant-scoped. |
| 4. Which starter rules are confirmed? | Negative net pay, overtime above 80 hours, leave below −2 and the demonstration PF formula. |
| 5. Which starter rules are provisional? | Gross and net reconciliation. They are distinctly labeled. |
| 6. What are the original rules? | Duplicates, overtime amount, deduction share and historical basic pay increases. |
| 7. Why a DSL? | A constrained expression tree supports nested formulas and comparisons without executable user code. |
| 8. What is a failing predicate? | True means that a flag should be raised. Applicability and missing inputs have separate outcomes. |
| 9. What happens with missing data? | Structural errors remain as invalid rows. Rules missing optional fields report not evaluated. |
| 10. How do readers know which rule ran? | The run snapshots active definitions, and findings include rule keys, versions and formulas. |
| 11. How does a simulation work? | The engine evaluates both conditions against the same records and compares source-row sets and departments. |
| 12. How do you prevent historical changes? | Editing creates another version and reanalysis creates a new run with the previous source snapshot. |
| 13. Why Isolation Forest? | It scores how readily a record is isolated by randomized splits without requiring anomaly labels for training. |
| 14. What does LOF contribute? | It estimates local density relative to neighbors, giving a second view of unusual feature combinations. |
| 15. How does the statistical detector work? | It computes robust deviations with median absolute deviation and quartile fences. |
| 16. Which ML features are used? | Normalized pay ratios, overtime hours, leave and cohort-adjusted basic pay, with historical comparisons when available. |
| 17. How is target leakage handled? | Ground truth is kept in a separate synthetic CSV. Names and direct identifiers are excluded from inference features. |
| 18. How are false positives controlled? | The model uses conservative historical thresholds, global and local evidence and a reported clean control. |
| 19. Does the score predict fraud? | The score represents review priority. The UI displays the strongest signal, related signals and financial contribution. |
| 20. How are payroll calculations accurate? | Authoritative values use Decimal with an explicit rounding policy and tolerance. |
| 21. How do you deduplicate financial exposure? | The engine picks one delta per component and applies a documented precedence per source row. |
| 22. Is duplicate exposure confirmed? | The extra row's positive net amount estimates exposure under a reused reference. A reviewer verifies actual payment status. |
| 23. What happens after approval? | An approved overlay appears in a corrected workbook. The original source snapshot remains available and unchanged. |
| 24. Can users approve their own changes? | The decision route requires a separate authorized identity and atomically changes only an outstanding request. |
| 25. How does Copilot answer questions? | It routes the request to an allowlisted tool scoped to the authorized run and formats the returned evidence. |
| 26. How are model hallucinations reduced? | Tool outputs determine numerical text. Generated rule drafts must pass schema validation and a human simulation and publication step. |
| 27. What if Ollama is offline? | Payroll auditing stays available. Supported questions use built-in evidence tools and the UI labels their execution mode. |
| 28. What protects sensitive payroll fields? | Tenant filters, role checks, HTTP-only sessions, validation, local inference and restricted report downloads limit exposure. |
| 29. How are policy documents used? | The organization library indexes extracted excerpts and returns links and version references for matching queries. |
| 30. How do you evaluate the detectors? | Score held-out synthetic source-row labels against detector output and report each confusion matrix plus runtime. |
| 31. How does the application scale? | Jobs are claimed once, analysis uses batch writes and vectorized features, and findings use database pagination. |
| 32. What is the forecasting assumption? | Completed periods form a short, evenly spaced series. Backtests compare transparent baseline methods and score their errors. |
| 33. What is required for production? | Real-data evaluation, managed TLS and key rotation, explicit retention and access policies, backup exercises and independent security review. |
| 34. What did AI development tools contribute? | Codex helped design, implement, diagnose and test the application. Results in the submission come from recorded execution. |
