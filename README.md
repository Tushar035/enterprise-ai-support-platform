# Enterprise AI Support Platform — M0 Starter

## What this starter contains
- React + TypeScript frontend
- Python + FastAPI backend
- PostgreSQL 16 in Docker Compose
- Backend health endpoint and pytest test
- GitHub Actions CI workflow

## Prerequisites
Install Python 3.11+, Node.js 20+, npm, Docker Desktop/Engine, Git and (recommended) VS Code.

Check:
```bash
python --version
node --version
npm --version
docker --version
docker compose version
```

## 1. Start PostgreSQL
From the project root:
```bash
docker compose up -d postgres
docker compose ps
```
Local-only connection: localhost:5432, database `support_platform`, username `support_user`, password `local_dev_password`. Never use these credentials in production.

## 2. Start FastAPI
macOS/Linux:
```bash
cd backend
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```
Windows PowerShell:
```powershell
cd backend
py -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```
Open http://localhost:8000/api/v1/health and http://localhost:8000/docs.

## 3. Start React
In a second terminal:
```bash
cd frontend
npm install
npm run dev
```
Open http://localhost:5173. The Vite proxy forwards `/api` requests to FastAPI.

## 4. Run backend tests
In a third terminal:
```bash
cd backend
# Activate the virtual environment first if it is not active
pytest
```

## 5. First Git commit
```bash
git init
git add .
git commit -m "chore: create initial full-stack foundation"
```
Create an empty GitHub repository, add its remote, and push using GitHub's instructions.

## Structure
```text
backend/app/              FastAPI application
backend/tests/            Backend tests
frontend/src/             React application
.github/workflows/        CI workflow
docker-compose.yml        Local PostgreSQL
```

## Important
This is a learning scaffold, not production-ready. Database integration, migrations, authentication, tenant isolation, document ingestion, RAG, ticketing, secrets management and production deployment are future milestones. Use synthetic data only; never use real customer, patient, banking or other sensitive information.
