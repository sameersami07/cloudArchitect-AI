# CloudArchitect AI
**A constraint-aware, Google Cloud infrastructure planning and cost estimation prototype**  
React + Tailwind CSS + React Flow · FastAPI · SQLite · Optional Gemini Developer API · Terraform JSON

## Start locally for ₹0
You need Python 3.11+ and Node.js 20.19+ or 22.12+ (Node 24 recommended). No Google Cloud billing account, API key or Terraform executable is needed for demo mode. Internet is needed for first dependency installation. The app is local-only, single-user, and unauthenticated; do not expose it publicly.

### Windows (VS Code, PowerShell)
Extract the ZIP, open the CloudArchitect-AI folder in VS Code, and use two terminals.

**Terminal 1: backend**
```powershell
cd backend
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m uvicorn main:app --host 127.0.0.1 --port 8000
```
**Terminal 2: frontend** (from the project root)
```powershell
cd frontend
npm ci
npm run dev
```
Open http://127.0.0.1:5173. Press **Generate architecture** using the included e-commerce example.

### macOS / Linux
```sh
cd backend
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python -m uvicorn main:app --host 127.0.0.1 --port 8000
```
In a second terminal, from the root:
```sh
cd frontend
npm ci
npm run dev
```

### Optional Gemini (never required)
1. Open https://aistudio.google.com/apikey and obtain a key from an explicitly unbilled project with eligible free quota. Do **not** add paid billing.
2. Copy backend/.env.example to backend/.env.
3. Set GEMINI_API_KEY and GEMINI_FREE_TIER_CONFIRMED=true. Select a currently eligible free-tier model in GEMINI_MODEL (see https://ai.google.dev/gemini-api/docs/pricing). This software cannot independently verify a user's billing setup.
4. Restart FastAPI. Toggle Use Gemini before submitting.
5. Gemini provides bounded JSON database classification and a summary. Explicit database selections override the result. Numeric constraints, prices, resource templates, and checks remain deterministic.
6. Failure, quota exhaustion, absent key or invalid JSON falls back to local rules. No paid API fallback. Do not submit confidential descriptions to a free AI endpoint. The application will store the input and summary locally.

## Demonstration script
1. Generate the default e-commerce design and explain the UI diagram.
2. Open **Cost optimization** to compare Economy and Balanced request-based Cloud Run with Always-on instance billing.
3. Change the budget to ₹1, regenerate, and show the explicit constraint failure.
4. Change database to NoSQL; compare Firestore against your original SQL design (the system never silently switches a user's explicit database requirement).
5. Open **Advanced tools** for local template checks and the optional CLI validation workflow.
6. Download the Terraform ZIP and PDF report; open **Project history** to reload the saved projects.
7. Open **Advanced tools** for workload simulation, constraint-aware optimization, a repeatable 100-scenario evaluation, and optional local Terraform/Checkov checks.

## Implementation
```text
frontend/           React, Vite, Tailwind, React Flow, Recharts
backend/main.py     FastAPI routes, SQLite persistence, report and ZIP export
backend/engine.py   Local/Gemini analysis, candidate costing and selection,
                    Terraform template generation and local policy checks
backend/data/       Editable pricing snapshot with official source URLs
tests/test_app.py   Determinism, input validation, API, persistence, exports,
                    fallback, database options, infeasible constraints
```
Swagger API docs: http://127.0.0.1:8000/docs

### API
- GET /api/health — mode and catalog
- POST /api/projects — generate, validate and save a proposal
- POST /api/simulate — evaluate a temporary workload scenario without saving it or calling Gemini
- POST /api/evaluate — evaluate 100 deterministic workload scenarios without saving projects
- GET /api/projects — saved history
- GET /api/projects/{id} — one saved proposal
- DELETE /api/projects/{id} — delete stored proposal
- GET /api/projects/{id}/terraform — Terraform ZIP
- GET /api/projects/{id}/report — PDF report
- POST /api/projects/{id}/validate — run Terraform provider validation and Checkov when both CLIs are installed

### Deploying the frontend and backend separately
The frontend sends API requests to `/api` on the same origin by default, which works with the local Vite proxy. For separate deployments, set `VITE_API_BASE_URL` in the frontend host's environment to the FastAPI service origin, for example `https://your-backend.example` (do not append `/api`). Vite embeds this value at build time, so redeploy the frontend after changing it. The frontend reads only this URL; never put `GEMINI_API_KEY` in a `VITE_` variable.

For GitHub Pages, the workflow in `.github/workflows/deploy-pages.yml` builds and deploys the frontend when changes are pushed to `main`, and attempts to enable Pages automatically. If that step lacks permission, open repository **Settings → Pages** and select **GitHub Actions** as the source. It defaults `VITE_API_BASE_URL` to the current backend origin; override it with a repository Actions variable of the same name if your backend URL differs. Do not append `/api`. The project site URL is `https://sameersami07.github.io/cloudArchitect-AI/`.

Set `GEMINI_API_KEY` and `GEMINI_FREE_TIER_CONFIRMED=true` in the backend host's environment to enable Gemini. Check `https://your-backend.example/api/health`: `status` should be `ok`, and `gemini_enabled` should be `true`. If the browser still cannot connect, check that the backend allows the exact frontend origin in `backend/main.py`. The deployed Vercel and GitHub Pages origins are allowed by default.

### Advanced tools
Gemini can recommend a bounded architecture pattern and database from the application description. Its response is schema-checked and retried up to two times when the design is invalid; the deterministic planner still controls costs, supported resources and constraints. The built-in optimizer supports a minimum capacity-headroom constraint and a lowest-cost or balanced objective. The simulator is temporary and deterministic. The evaluation dashboard varies traffic, latency, peak load and budget across exactly 100 scenarios.

The optional validation endpoint only scans a project generated and saved by this app. If Terraform is installed it runs `terraform init -backend=false` and `terraform validate`; if Checkov is installed it scans the generated resource blocks. Commands execute in a temporary directory with credentials removed from the child-process environment. Terraform may download provider plugins. No `terraform apply` command is run, and no cloud resources are deployed.

On Windows, install Checkov into the backend virtual environment with `.\backend\.venv\Scripts\python.exe -m pip install -r backend\requirements-tools.txt`; install Terraform separately with `winget install --id Hashicorp.Terraform --exact`. The validation page reports a clear unavailable status if either CLI is missing.

### Deterministic cost optimizer
The scope is one Cloud Run application in us-central1. Each plan estimates 30-day traffic from requests/day, duration and effective concurrency. Request billing uses idealized active instance seconds; instance billing includes a minimum one always-on instance. The engine estimates peak instance demand, applies the candidate caps, and compares the sum of rounded monthly service costs to budget. It selects the cheapest feasible candidate, or reports that no candidate satisfies all modeled constraints. Explicit SQL/NoSQL/no-database requirements are preserved. Object storage and data transfer are separately estimated. The dataset uses a fixed illustrative INR conversion, representative public list prices and simplified workload assumptions; no free credits are deducted. Change backend/data/pricing.json to update rates; restart the backend. Saved projects retain their original pricing snapshot.

### Terraform and safety
The ZIP contains declarative main.tf.json, example variable values, and a README. It includes Cloud Run, dedicated service account, optional private Cloud Storage bucket, Secret Manager, and optional Cloud SQL private VPC resources or Firestore. No password, API key, public IAM grant, or automatic provisioning is included. The illustration represents planned dependencies; user must configure IAM, application integration, actual secret values, APIs and image separately. Terraform's provider schema validation is not automatically executed by the web app. To perform it, install Terraform and extract the generated ZIP:
```sh
terraform init -backend=false
terraform validate
```
Provider plugin download requires internet. Do not run terraform apply or authenticate to a billable project. The app does not invoke Terraform provisioning, use cloud admin credentials or enable billing. Local checks are sample policy assertions, not a complete security assessment. The candidate database sizing and traffic capacity are heuristics, not workload benchmarks; public ingress still requires authenticated invocation.

### Tests
Install backend dependencies and httpx in a virtual environment:
```sh
python -m pip install -r backend/requirements.txt httpx
python -m unittest discover -s tests -v
cd frontend
npm ci
npm run build
```
API tests use a temporary SQLite database and force offline mode.

### Scope and limitations
This is a functional planning prototype, not production infrastructure. Estimates omit tax, backups, logging, build, startup overhead, and many complex billing dimensions. Pricing rates and FX are not live. The optimizer compares three predefined Cloud Run profiles rather than arbitrary multi-cloud designs; no benchmark proves performance or savings. No actual cloud resource is created. Demo mode does not use a generative model; the optional integration must be tested with the user's own eligible unbilled key. Generative AI is constrained to classification and explanation, rather than arbitrary Terraform generation, for reproducibility and safety.
