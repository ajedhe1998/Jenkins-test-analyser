# AI Test Failure Analyzer (MVP)

MVP web app for AI-based analysis of failed Cucumber scenarios from Jenkins.

Flow:
`Jenkins Pipeline -> Cucumber JSON Report -> FastAPI Analysis -> React Dashboard`

## Architecture (Simple + Production-Like)

- Frontend (`React + Vite`) calls backend only.
- Backend (`FastAPI`) hides Jenkins credentials and AI API key.
- Jenkins report is fetched in real time from latest build artifact (or local mock file for development).
- Parser extracts only failed scenarios/steps.
- AI analysis is done by direct LLM HTTP call in backend (no LangChain).
- Latest analysis is stored in memory only (no DB/cache/history in MVP).

## Folder Structure

```text
.
├── backend
│   ├── .env.example
│   ├── requirements.txt
│   └── app
│       ├── main.py
│       ├── api
│       │   └── routes.py
│       ├── core
│       │   ├── config.py
│       │   ├── exceptions.py
│       │   └── state.py
│       ├── models
│       │   └── schemas.py
│       └── services
│           ├── ai_service.py
│           ├── analysis_service.py
│           ├── jenkins_service.py
│           ├── parser_service.py
│           └── prompt_builder.py
├── frontend
│   ├── index.html
│   ├── package.json
│   ├── vite.config.js
│   └── src
│       ├── App.jsx
│       ├── api.js
│       ├── index.css
│       └── main.jsx
└── samples
    └── cucumber-report.sample.json
```

## Backend API

- `GET /health`
- `GET /pipelines`
- `POST /analyze-latest`
- `POST /analyze-today`
- `POST /analyze-report`
- `GET /analysis/latest`

### Response fields per analyzed failure

- `root_cause`
- `category`
- `fix_suggestion`
- `confidence`
- `pipeline_name`
- `pipeline_url`
- `build_number`
- `build_url`
- `pipeline_summaries` (pipeline-level build/failure totals)

## Error Handling Included

- Jenkins report not found -> `404`
- Invalid JSON/report format -> `422`
- Empty failures -> `422`
- AI API failure/parsing failure -> `502`

## Local Setup

## 1. Backend

```bash
cd backend
cp .env.example .env
```

Edit `.env` as needed. Default `.env.example` is already set for local Jenkins + local Ollama:

```env
JENKINS_BASE_URL=http://localhost:8080
JENKINS_JOB_NAME=test-pipline
PIPELINES_CONFIG_PATH=config/pipelines.json
MOCK_JENKINS_REPORT_FILE=
AI_PROVIDER=ollama
AI_MODEL=phi3
AI_BASE_URL=http://localhost:11434
```

Install deps and run:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

## 2. Frontend

```bash
cd frontend
npm install
npm run dev
```

Vite runs on `http://localhost:5173` and proxies `/api/*` to backend `http://localhost:8000`.

## 3. Use the App

- Open `http://localhost:5173`
- Maintain pipeline URLs in `backend/config/pipelines.json`
- Click **Analyze today's builds**
- Dashboard shows:
  - pipeline name and pipeline URL
  - build number and build URL
  - failed scenario
  - failed step
  - raw error message
  - AI root cause
  - AI category
  - AI fix suggestion
  - confidence

Sample `backend/config/pipelines.json`:

```json
{
  "pipelines": [
    {
      "name": "test-pipline",
      "url": "http://localhost:8080/job/test-pipline/"
    },
    {
      "name": "test-pipline-health-check",
      "url": "http://localhost:8080/job/test-pipline-health-check/"
    }
  ]
}
```

## Using Local Mock Report (Optional)

If Jenkins is unavailable, switch to sample data:

```env
MOCK_JENKINS_REPORT_FILE=../samples/cucumber-report.sample.json
AI_PROVIDER=mock
```

## Using Real Jenkins + OpenAI-Compatible API

Set in `backend/.env`:

```env
MOCK_JENKINS_REPORT_FILE=
JENKINS_BASE_URL=https://your-jenkins-url
JENKINS_USERNAME=...
JENKINS_API_TOKEN=...
JENKINS_JOB_NAME=...
JENKINS_REPORT_PATH=cucumber-report.json

AI_PROVIDER=openai
AI_API_KEY=...
AI_MODEL=gpt-4.1-mini
AI_BASE_URL=https://api.openai.com/v1
```

## Quick API Examples

Analyze latest Jenkins run:

```bash
curl -X POST http://localhost:8000/analyze-latest
```

Analyze all Jenkins builds from today:

```bash
curl -X POST http://localhost:8000/analyze-today
```

Get configured pipeline tabs:

```bash
curl http://localhost:8000/pipelines
```

Analyze today's builds for multiple pipelines:

```bash
curl -X POST http://localhost:8000/analyze-today \
  -H "Content-Type: application/json" \
  -d '{
    "pipelines": [
      "test-pipline",
      "http://localhost:8080/job/test-pipline-health-check/"
    ]
  }'
```

Analyze custom report payload:

```bash
curl -X POST http://localhost:8000/analyze-report \
  -H "Content-Type: application/json" \
  -d @- <<'JSON'
{
  "report": []
}
JSON
```

## Docker (Run Both Services)

From project root:

```bash
docker compose up --build
```

App URLs:

- Frontend: `http://localhost:8080`
- Backend health: `http://localhost:8000/health`

Notes:

- `docker-compose.yml` starts 2 containers: `frontend` (Nginx) and `backend` (FastAPI).
- Frontend proxies `/api/*` to backend using `BACKEND_URL`.
- Backend CORS origin is set to `http://localhost:8080` in compose.

## AWS Deployment (ECR + ECS Fargate)

### 1) Build and Push Images

```bash
export AWS_REGION=ap-south-1
export ACCOUNT_ID=$(aws sts get-caller-identity --query Account --output text)

aws ecr create-repository --repository-name jenkins-analyzer-backend
aws ecr create-repository --repository-name jenkins-analyzer-frontend

aws ecr get-login-password --region "$AWS_REGION" \
  | docker login --username AWS --password-stdin "$ACCOUNT_ID.dkr.ecr.$AWS_REGION.amazonaws.com"

docker build -t "$ACCOUNT_ID.dkr.ecr.$AWS_REGION.amazonaws.com/jenkins-analyzer-backend:latest" ./backend
docker push "$ACCOUNT_ID.dkr.ecr.$AWS_REGION.amazonaws.com/jenkins-analyzer-backend:latest"

docker build -t "$ACCOUNT_ID.dkr.ecr.$AWS_REGION.amazonaws.com/jenkins-analyzer-frontend:latest" ./frontend
docker push "$ACCOUNT_ID.dkr.ecr.$AWS_REGION.amazonaws.com/jenkins-analyzer-frontend:latest"
```

### 2) Register ECS Task Definition

Use the template at `deploy/ecs-task-definition.example.json`, replace placeholders, then run:

```bash
aws ecs register-task-definition --cli-input-json file://deploy/ecs-task-definition.example.json
```

### 3) Deploy / Update ECS Service

After creating the ECS service once (with ALB target on frontend container port `80`), deploy updates with:

```bash
aws ecs update-service \
  --cluster <cluster-name> \
  --service <service-name> \
  --force-new-deployment
```
