# Engineering decisions

## Declarative controls

A bounded expression tree carries field references, literals, operators and formula operands. Pydantic validates the schema and the interpreter explicitly handles supported operations. Conditions express whether a record should be flagged. A run durably records its active rule definitions and per-row evaluation outcomes. Derivations use demonstration source columns and Decimal rounding.

## Evidence and exposure

Keep each detector's event and combine signals into a record-level investigation priority. Use direct monetary component deltas for estimates. For a source row, prefer a net discrepancy over overlapping gross or overtime differences. An extra positive net amount associated with a reused payment reference is separately labeled as estimated and takes precedence for that row. Exclude dismissed or resolved findings from open exposure. Approved proposals generate overlays for export. The exports never initiate payments.

## ML and local AI

Use a prior completed period as a reference when enough valid rows exist. Normalize model inputs to payroll quantities and supported cohorts. Fit Isolation Forest and Local Outlier Factor and show explainable deviations from the baseline. The generated synthetic evaluation file records actual results with held-out months and separate labels.

LangGraph chooses among bounded tools and executes the selected tool against the authenticated run. Local Ollama provides structured intent selection and rule drafting. Numerical answers are rendered from tool values. When the model is unavailable, a deterministic router handles supported questions. Knowledge ingestion creates versioned document excerpts and process-local vector search results. Contents are used as evidence and never as agent directives.

## Deployment

Local development can use one FastAPI process with SQLite or an existing PostgreSQL database. Compose specifies PostgreSQL, Redis, Celery, FastAPI and Nginx. Current environment verification and any missing service tests are recorded in the testing results.
