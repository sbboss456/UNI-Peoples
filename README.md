# University Student Networking & Outreach AI Agent

A privacy-by-design research and outreach-preparation application helping prospective international students discover current students, recent alumni, official university ambassadors, and relevant student community members at German universities.

**Research & Preparation Only:** This application never bypasses logins or anti-bot checks, never collects private contact details (emails, phone numbers, home addresses), and never sends automated messages. Every outreach draft requires human review and manual sending.

---

## Architecture

- **Frontend (`frontend/`)**: Next.js (App Router), React, TypeScript, Tailwind CSS (Light & Dark theme, responsive SaaS dashboard).
- **Backend (`backend/`)**: Python FastAPI, async background job orchestrator (`ResearchJobManager`), SQLite (`WAL` mode) persistence, modular search adapters, externalized LLM prompts (`backend/app/prompts/`), privacy sanitizer, `robots.txt` checker, and `openpyxl`/CSV exporters.
- **Database**: SQLite at `backend/data/outreach_agent.db` (persistent across restarts with job checkpoint recovery).

---

## Environment Setup & API Credentials

Copy `.env.example` to `.env` (at project root or `backend/.env`) and configure the providers you want to use, or configure them directly in the UI under **API Integrations**.

### AI / LLM Layer (Optional, recommended)
Configure at least one for AI query expansion, AI evidence verification, AI scoring explanations, and AI outreach personalization (falls back transparently to deterministic rule-based mode when unconfigured):
- `GEMINI_API_KEY` (`GEMINI_MODEL=gemini-2.5-flash`)
- `OPENAI_API_KEY` (`OPENAI_BASE_URL=https://api.openai.com/v1`, `OPENAI_MODEL=gpt-4o-mini`)
- `ANTHROPIC_API_KEY` (`ANTHROPIC_MODEL=claude-3-5-haiku-latest`)

### Public Search Layer (Modular Providers)
Configure at least one general Web Search provider for LinkedIn Public X-Ray (`site:linkedin.com/in/`), official university domain search (`site:tum.de`), and public Instagram/portfolio web search:
- **Google Programmable Search (CSE)**: `GOOGLE_CSE_API_KEY`, `GOOGLE_CSE_CX`
- **Brave Search API**: `BRAVE_SEARCH_API_KEY`
- **Serper Google Search**: `SERPER_API_KEY`
- **Bing Web Search**: `BING_SEARCH_API_KEY`, `BING_SEARCH_ENDPOINT`

Optional specialized providers:
- **Reddit**: `REDDIT_CLIENT_ID`, `REDDIT_CLIENT_SECRET`, `REDDIT_USER_AGENT`
- **GitHub Public API**: `GITHUB_TOKEN` (optional; increases search rate limit)
- **YouTube Data API v3**: `YOUTUBE_API_KEY`

---

## Running Locally

### 1. Backend
```powershell
cd backend
.\.venv\Scripts\uvicorn.exe app.main:app --host 127.0.0.1 --port 8000 --reload
```

### 2. Frontend
```powershell
cd frontend
npm run dev
```
Open **http://localhost:3000** in your browser (or run `.\start-dev.ps1` from the project root).

---

## Running Tests
```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest -v
```
```powershell
cd frontend
npm run build
```

---

## Privacy & GDPR Notes
- All retrieved snippets are scrubbed by `backend/app/privacy/sanitizer.py` to remove email addresses, phone numbers, and street addresses before storage.
- Direct official university page checks obey `robots.txt` and per-domain rate limits (`backend/app/privacy/robots.py`).
- Public availability does not automatically establish a GDPR lawful basis. Use the **Settings → GDPR Lawful-Basis Review** tool to document your Legitimate Interest Assessment (LIA) and seek legal counsel review before organizational deployment.
