# Testing results

The verification uses fictional data on the Windows workstation. PostgreSQL 18 was started on loopback from an isolated workspace cluster. Both Alembic revisions applied successfully. The backend readiness endpoint returned `postgresql`.

| Check | Observed result |
| --- | --- |
| Backend tests | 31 passed. Coverage includes validation, exact arithmetic, rule outcomes, simulation, a rerun, independent approval, export parsing, tenant isolation, Copilot authorization, compound rule construction and policy retrieval. |
| Ruff and Python package check | Ruff passed. The virtual environment reported no broken requirements. |
| Frontend | TypeScript production build, ESLint and four Vitest component checks passed. |
| Chrome Playwright | Three scenarios passed against an isolated PostgreSQL 18 demo in 14.4 seconds. The workflow exercised upload, validation, findings, rules, reruns, Copilot fallback, PDF export, independent approval, and mobile navigation. |
| Deployment files | Compose YAML parsed. Both PowerShell and shell scripts passed syntax checks. Docker and live Redis/Celery integration were unavailable. |

## Fictional 300-row detection benchmark

The current period contains 48 independently labeled planted source rows. The reference uses a clean prior period, and the same detectors were checked against a separate clean-control batch. The combined system flagged all 48 planted rows and zero clean-control rows. Rule and validation checks alone found 42 planted rows.

| Detector | Precision | Recall | F1 | False positives |
| --- | ---: | ---: | ---: | ---: |
| Rules and validation | 100.00% | 87.50% | 93.33% | 0 |
| Robust statistical detection | 100.00% | 20.83% | 34.48% | 0 |
| Isolation Forest | 100.00% | 6.25% | 11.76% | 0 |
| Local Outlier Factor | 100.00% | 18.75% | 31.58% | 0 |
| ML consensus | 100.00% | 4.17% | 8.00% | 0 |
| Hybrid | 100.00% | 100.00% | 100.00% | 0 |

The ML consensus contributes review evidence under conservative thresholds. The large gap between standalone and hybrid recall illustrates the value of the deterministic and statistical layers for this dataset.

## Measured processing time

Sample and parse timing includes synthetic input generation, CSV serialization and normalization. Analysis timing includes rule evaluation, feature preparation and model inference. These are single-machine component measurements. The exact timings, confusion matrices and category counts are in [evaluation.json](../data/evaluation.json).

| Rows | Generate, parse and normalize | Rules and inference |
| ---: | ---: | ---: |
| 300 | 36 ms | 137 ms |
| 1,000 | 116 ms | 159 ms |
| 5,000 | 639 ms | 592 ms |
| 10,000 | 1,261 ms | 1,026 ms |

No official IMS dataset was evaluated. Structured-output failure and successful draft gating cases in the automated suite mock the local model response.

## End-to-end processing on PostgreSQL

These separate runs included normalization, the immutable run snapshot, hybrid inference, persisted rule evaluations and anomaly inserts. Timing excludes reference fixture creation, HTTP transfer and worker scheduling.

| Rows | Ingest and snapshot | Analyze and write results |
| ---: | ---: | ---: |
| 300 | 67 ms | 208 ms |
| 1,000 | 194 ms | 429 ms |
| 5,000 | 1,021 ms | 2,036 ms |
| 10,000 | 2,316 ms | 4,298 ms |

Raw measurements are in [database-benchmark.json](../data/database-benchmark.json). In the 300-record benchmark, two records produced ML findings without a deterministic rule violation.

## Live local inference

Ollama 0.40.19 on Windows ran the installed `qwen2.5:0.5b` model on CPU. The real classifier selected the summary tool for a PostgreSQL rerun. The response reconciled with the run's 79 anomaly events. In the original 300-record run, Chrome displayed 73 events and the **Local Ollama** execution label.

The live model produced a 60-hour overtime draft. It remained inactive, publication before simulation returned HTTP 409, and simulation flagged six source records. The test recorded 873 ms for the grounded query and 1,254 ms for the draft. [API evidence](../data/local-ai-smoke.json) · [Live Copilot screenshot](screenshots/copilot-live.png)

The exact compound rule from the brief also passed on the running PostgreSQL demo. Ollama supplied the draft metadata and the application preserved the explicit 60-hour and 20% conditions in the validated rule tree. The simulation flagged three source records and the draft remained inactive. [Compound draft evidence](../data/local-ai-compound.json)
