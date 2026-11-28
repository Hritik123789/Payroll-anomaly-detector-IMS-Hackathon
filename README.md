# PayGuard AI

**Detect Errors. Explain Risks. Prevent Financial Losses.**

PayGuard AI is a local payroll auditing workspace for IMS Hackathon 2026, Nucleii track, problem NUC-05. It validates CSV and XLSX files, runs versioned payroll controls and statistical and ML detectors, and produces evidence for human review. The demo uses fictional employees, a 300-row current period and twelve reference periods.

## Try the demo

Open the local workspace at **http://127.0.0.1:8000**. The Vite development server uses port 5173. Choose **Payroll manager**, select **Fill demo login**, and sign in. The shared fictional password is `PayGuard-Demo-2026!`.

| Role | Fictional demo email |
| --- | --- |
| Administrator | admin@payguard.demo |
| Payroll manager | manager@payguard.demo |
| Payroll analyst | analyst@payguard.demo |
| Auditor | auditor@payguard.demo |
| Approver | approver@payguard.demo |

The demo accounts exist only after running the fictional seed with `PAYGUARD_DEMO=1`. Keep the demo loopback-only and use only fictional data in this profile.

## Start with Docker Compose

Install Docker with Compose v2, Python 3.10+ to run setup, and allow Docker to pull the development images.

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\setup.ps1 -Compose -Demo
```

```sh
sh scripts/setup.sh --compose --demo
```

Open **http://127.0.0.1:8080**. Compose runs PostgreSQL, Redis, a migration service, FastAPI, a Celery worker and Nginx. The database and broker use the internal network. If reusing an existing `.env`, set `PAYGUARD_DEMO=1` there to preserve demo mode across restarts. Use URL-safe generated PostgreSQL credentials. Change the configured web port with `PAYGUARD_WEB_PORT`.

## Start without Docker

Install Python 3.10+ and Node.js 22. The default single-process development profile uses SQLite and FastAPI background tasks. To use PostgreSQL, point `DATABASE_URL` at a dedicated database before setup. Both profiles use the same Alembic migrations.

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\setup.ps1 -Demo
powershell -ExecutionPolicy Bypass -File .\scripts\start-local.ps1 -Demo
```

```sh
sh scripts/setup.sh --demo
sh scripts/start-local.sh --demo
```

Open **http://127.0.0.1:8000**. Local server readiness is available at `/api/v1/ready`, and API documentation is at `/docs`. To hot reload, run Uvicorn from `backend` and `npm run dev` from `frontend` in separate terminals. With the Vite proxy, open port 5173.

```powershell
# Terminal 1, from the repository root
$env:PAYGUARD_DEMO='1'
Set-Location backend
..\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000

# Terminal 2, from the repository root
Set-Location frontend
npm.cmd run dev
```

## Local AI

Start Ollama on loopback and explicitly choose an installed instruction model in `OLLAMA_MODEL` or the Copilot selector. The app checks the local runtime for installed tags. A compact model can test the connection. A larger instruction model generally handles complex rule trees more reliably. Download a model only after deciding which one to use.

```sh
ollama serve
# In a second terminal, choose a model to download
ollama pull qwen2.5:0.5b
```

For the optional Compose service, use `docker compose --profile local-ai up -d` and explicitly pull a model with `docker compose exec ollama ollama pull <installed-model-tag>`. To connect to host Ollama from Compose, set `PAYGUARD_CONTAINER_OLLAMA_URL=http://host.docker.internal:11434` and configure the runtime to accept the container connection. Keep that service restricted to trusted clients. Use `/api/v1/ai/status` after signing in to verify discovery.

Set `OLLAMA_NO_CLOUD=1` in the environment that starts Ollama. The bundled Compose configuration sets it by default. [Ollama documentation](https://docs.ollama.com/)

Copilot can answer supported payroll queries with built-in scoped tools when Ollama is offline. The UI labels that execution mode. AI rule drafting requires an installed local model, validates output with the same typed rule schema, and requires a human to simulate and publish the inactive version.

## Data and demo reset

The upload wizard can load the fictional sample directly. Generate files with `python -m app.seed --generate` from `backend` while demo mode is enabled. Files land in `data/generated`. Ground-truth labels are kept in a separate CSV. Import the official IMS dataset later using the same upload and mapping wizard once it is available. Import demo history from earliest to latest when using an empty database.

To rebuild the specially named fictional tenant, use `python -m app.seed --reset --confirm RESET-FICTIONAL-DEMO --generate` with `PAYGUARD_DEMO=1`. This permanently replaces the seeded tenant's local records. It is intended for a dedicated fictional demo database.

For a fresh organization outside the demo, run `python -m app.bootstrap "<organization>" "<administrator-email>" "<administrator-name>"` from `backend` against the migrated database. Setup prompts for the initial password and installs the starter controls.

## Verify

```text
backend:  python -m alembic upgrade head
backend:  python -m pytest -q
backend:  python -m ruff check .
backend:  python -m app.evaluation
backend:  python -m app.smoke_local_ai --url http://127.0.0.1:8000 --model qwen2.5:0.5b
frontend: npm ci
frontend: npm run build
frontend: npm run lint
frontend: npm test
frontend: npm run test:e2e
```

Run Playwright against a disposable seeded demo instance. Set `PAYGUARD_E2E_URL` for its address and `PAYGUARD_CHROME` to use an installed Chromium executable. Otherwise install the Playwright browser with `npx playwright install chromium`. Set `PAYGUARD_SCREENSHOTS` to an output directory if you want submission screenshots.

## Guides

- [Seven-minute demonstration](docs/DEMO.md)
- [Architecture and operational boundaries](docs/ARCHITECTURE.md)
- [Database relationships](docs/DATABASE_SCHEMA.md)
- [Hackathon submission and traceability](docs/HACKATHON_SUBMISSION.md)
- [Technical presentation and judge questions](docs/TECHNICAL_PRESENTATION.md)
- [Measured test and model results](docs/TESTING_RESULTS.md)
- [Known limitations](docs/KNOWN_LIMITATIONS.md)
- [Project status](PROJECT_STATUS.md)
