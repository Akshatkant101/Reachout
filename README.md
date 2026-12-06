# Reachout: AI Cold-Email Tool for Indian Startups

Upload your CV, get a ranked list of Indian startup founders who match you, and get a personalised, fact-checked cold email for each one. You review, edit and send. Built for the Proofr Founding Full-Stack Internship assignment.

> **Safety:** this tool never emails real founders. Every send is locked to the developer's own address (`TEST_RECIPIENT`).

---

## How it works

```
CV / profile form
      |
      v
[1. Parse]  PyMuPDF -> text -> small LLM -> JSON fact sheet (editable)
      |
      v
[2. Match]  embeddings (MiniLM) + rule bonuses -> ranked founders + reasons
      |
      v
[3. View]   founder profile page: background, startup, why you match
      |
      v
[4. Draft]  LLM writes email from verified facts only
            -> grounding check (every claim must exist in a fact sheet)
            -> regenerate if a claim fails
      |
      v
[5. Send]   user edits -> test send via Gmail SMTP (to yourself only)
      |
      v
[6. Track]  Drafted -> Sent -> Replied -> Follow-up
```

### Matching logic

`score = 0.6 * embedding_similarity + 0.4 * rule_bonuses`

Rule bonuses: same college, shared skills, same city, same domain/sector, shared past company. Each match stores a plain-English reason, for example "Both IIT Roorkee alumni; both built LLM agents".

### Keeping emails true

The drafting model sees only the two fact sheets and a template. A second pass extracts every factual claim from the draft and checks it against the fact sheets. Unsupported claims trigger a rewrite.

### Founder email finding (documented approach, test mode only)

1. Get the company domain from the startup record.
2. Generate pattern candidates: `first@`, `first.last@`, `f.last@`, `first_last@`.
3. Cross-check with any email publicly listed on the company site.
4. Verify: syntax check -> MX lookup -> SMTP RCPT probe -> catch-all detection.
5. Mark each address with a confidence level: `verified`, `likely`, `unverified`.

See the methodology doc for cost per 1,000 founders.

---

## Tech stack

| Layer | Choice | Why |
|---|---|---|
| Frontend | Next.js, Tailwind, shadcn/ui | Fast to build, free hosting on Vercel |
| Backend | FastAPI (Python) | Easy ML integration, async, auto docs |
| Database | Supabase Postgres + pgvector (SQLite fallback) | Free tier, vector search built in |
| CV parsing | PyMuPDF + local LLM | No paid API |
| LLM | Qwen2.5-3B or Llama-3.2-3B via Ollama / llama.cpp | Open source, runs on CPU |
| Embeddings | `all-MiniLM-L6-v2` (sentence-transformers) | Small, fast, free |
| Orchestration | LangGraph | Clear parse -> match -> draft pipeline |
| Email | Gmail SMTP (app password), Mailpit for local dev | Free, no domain needed |
| Hosting | Vercel (frontend), Hugging Face Space (backend) | Free tiers |

---

## Requirements

- Python 3.11+
- Node.js 20+
- Ollama installed (for local LLM)
- Docker (optional, for Mailpit and deployment)
- A throwaway Gmail account with 2-step verification and an app password
- A free Supabase project (or use SQLite locally)

### Backend (`backend/requirements.txt`)

```
fastapi
uvicorn[standard]
pydantic
python-dotenv
pymupdf
sentence-transformers
langgraph
langchain-core
ollama
psycopg[binary]
pgvector
sqlalchemy
dnspython
email-validator
python-multipart
pytest
```

### Frontend (`frontend/package.json` key deps)

```
next, react, tailwindcss, shadcn/ui, lucide-react, @tanstack/react-query, zod
```

---

## Project structure

```
reachout/
├── README.md
├── .gitignore
├── .env.example
├── docker-compose.yml          # Mailpit (+ optional Postgres)
│
├── backend/
│   ├── requirements.txt
│   ├── Dockerfile
│   └── app/
│       ├── main.py             # FastAPI entry
│       ├── config.py           # env loading
│       ├── db.py               # DB session
│       ├── models.py           # SQLAlchemy tables
│       ├── schemas.py          # Pydantic models
│       ├── routers/
│       │   ├── profile.py      # upload CV, edit fact sheet
│       │   ├── matches.py      # ranked founders
│       │   ├── founders.py     # profile view
│       │   ├── emails.py       # draft, edit, send
│       │   └── outreach.py     # tracker
│       ├── services/
│       │   ├── cv_parser.py    # PDF -> text -> JSON facts
│       │   ├── llm.py          # Ollama / llama.cpp wrapper
│       │   ├── embeddings.py   # MiniLM + vector search
│       │   ├── matcher.py      # scoring + reasons
│       │   ├── drafter.py      # email generation
│       │   ├── grounding.py    # claim verification
│       │   ├── mailer.py       # SMTP send (locked to TEST_RECIPIENT)
│       │   └── email_finder.py # pattern gen + verification
│       ├── graph/
│       │   └── pipeline.py     # LangGraph: parse -> match -> draft
│       └── prompts/
│       │   ├── extract_facts.txt
│       │   ├── draft_email.txt
│       │   └── verify_claims.txt
│   └── tests/
│       ├── test_matcher.py
│       ├── test_grounding.py
│       └── test_email_finder.py
│
├── frontend/
│   ├── package.json
│   └── src/
│       ├── app/
│       │   ├── page.tsx                # landing
│       │   ├── onboarding/page.tsx     # upload CV, edit facts
│       │   ├── matches/page.tsx        # ranked list
│       │   ├── founder/[id]/page.tsx   # profile view
│       │   ├── compose/[id]/page.tsx   # review + send
│       │   └── tracker/page.tsx        # outreach board
│       ├── components/
│       └── lib/api.ts
│
├── data/
│   ├── startups_seed.csv       # curated startups (100-150)
│   ├── founders_seed.csv       # founders linked to startups
│   ├── build_db.py             # clean, tag, embed, load into DB
│   └── SOURCES.md              # where each record came from
│
└── docs/
    ├── architecture.png
    ├── methodology.md          # draft of the Google Doc
    └── demo.gif
```

---

## Database tables

- `startups`: id, name, domain, sector, stage, city, description, why_work_here, embedding
- `founders`: id, startup_id, name, role, college, past_companies, skills, bio, email, email_status, embedding
- `users`: id, name, fact_sheet (JSON), embedding
- `matches`: id, user_id, founder_id, score, reasons
- `emails`: id, match_id, subject, body, grounding_passed, status
- `outreach`: id, email_id, stage, notes, updated_at

---

## API endpoints

| Method | Route | Purpose |
|---|---|---|
| POST | `/profile/upload` | Upload CV, return extracted facts |
| PUT | `/profile/{id}` | Edit fact sheet |
| GET | `/matches/{user_id}` | Ranked founders with reasons |
| GET | `/founders/{id}` | Founder profile |
| POST | `/emails/draft` | Generate and ground-check a draft |
| PUT | `/emails/{id}` | Save edits |
| POST | `/emails/{id}/send` | Test-send to yourself |
| GET/PATCH | `/outreach` | List and update tracker stages |

---

## Setup

### 1. Environment

```bash
cp .env.example .env
# Edit .env with your DATABASE_URL, TEST_RECIPIENT, and SMTP credentials
```

### 2. Database (PostgreSQL + pgvector)

**Option A — Hosted Postgres (Supabase or Neon):**
Set `DATABASE_URL` in `.env` (for example `postgresql+psycopg://user:password@host:5432/dbname?sslmode=require`).

**Option B — Local Docker Postgres (`pgvector/pgvector:pg16`):**
```bash
docker compose up -d postgres
# Matches the default DATABASE_URL in .env.example:
# postgresql+psycopg://reachout:reachout_dev_password@localhost:5432/reachout
```

Run Alembic migrations (`CREATE EXTENSION IF NOT EXISTS vector` + schema):
```powershell
Set-Location backend; .\.venv\Scripts\python.exe -m alembic upgrade head
```

### 3. LLM Providers (`LLM_PROVIDER_ORDER`)

Reachout tries LLM providers in the order specified by `LLM_PROVIDER_ORDER` (for example `ollama,groq` locally or `groq,ollama` on a hosted server), then falls back to the deterministic template:

- **Local Ollama (`ollama`)**: `ollama pull qwen2.5:3b` (`OLLAMA_URL`, `OLLAMA_MODEL`).
- **Groq / OpenAI-compatible (`groq`)**: set `LLM_BASE_URL`, `LLM_API_KEY`, and `LLM_MODEL` in `.env` (automatically skipped if `LLM_API_KEY` is empty).

Check live provider reachability via `GET /health/llm`.

### 4. Backend (FastAPI + Seed Data)

**Windows (PowerShell):**
```powershell
python -m venv backend\.venv
backend\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
backend\.venv\Scripts\python.exe data\build_db.py
backend\.venv\Scripts\python.exe -m uvicorn app.main:app --app-dir backend --reload
```

**macOS / Linux:**
```bash
cd backend && python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
alembic upgrade head
python ../data/build_db.py
uvicorn app.main:app --reload
```

Optional founder email verification CLI (non-sending MX + SMTP RCPT probe):
```powershell
backend\.venv\Scripts\python.exe data\find_emails.py --delay 1.5
```

API docs will be at `http://localhost:8000/docs` and health check at `http://localhost:8000/health`.

### 5. Backend Tests

Tests run in isolation against temporary SQLite DBs and mocked SMTP/DNS — they never touch your hosted database or send real emails:
```powershell
backend\.venv\Scripts\python.exe -m pytest backend\tests -v
```

### 6. Local Email Inbox (Mailpit)

```bash
docker compose up -d mailpit
```
Mailpit web UI runs at `http://localhost:8025` (SMTP on `localhost:1025` when `EMAIL_PROVIDER=mailpit`).
For Gmail SMTP test-sending, set `EMAIL_PROVIDER=smtp`, `SMTP_USER`, `SMTP_PASS` (Gmail App Password), and `TEST_RECIPIENT` in `.env`.

### 7. Frontend (Next.js + Tailwind)

```bash
cd frontend
npm install
npm run dev
```

### 8. Run Everything with Docker

```bash
# With hosted Postgres (Supabase/Neon in .env):
docker compose up --build

# Or with local Docker Postgres + Mailpit:
docker compose --profile local-db --profile mailpit up --build
```

### `.env.example`

```
DATABASE_URL=postgresql+psycopg://reachout:reachout_dev_password@localhost:5432/reachout
LLM_PROVIDER_ORDER=ollama,groq
OLLAMA_URL=http://localhost:11434
OLLAMA_MODEL=qwen2.5:3b
LLM_BASE_URL=https://api.groq.com/openai/v1
LLM_API_KEY=
LLM_MODEL=llama-3.1-8b-instant
EMAIL_PROVIDER=mailpit
SMTP_HOST=smtp.gmail.com
SMTP_PORT=587
SMTP_USER=
SMTP_PASS=
TEST_RECIPIENT=test@example.com
MAILPIT_HOST=localhost
MAILPIT_PORT=1025
CORS_ORIGINS=http://localhost:3000
```

---

## Data sourcing

Startups are curated from public sources (accelerator portfolios, startup directories, public launch pages), used within each site's terms and robots.txt. Each record is cleaned, tagged by sector and stage, and given a one-line reason it is worth working at. Every source is listed in `data/SOURCES.md`.

---

## Limitations (honest list)

- Small database (about 100-150 startups) by design; quality over volume.
- 3B local models are weaker than hosted ones; the grounding check offsets this.
- SMTP email probing is unreliable from cloud IPs and with catch-all domains.
- Test-send only; no real outreach, bounce handling or reply detection.
- Single-user, no auth beyond a basic session.

---

## Roadmap (beyond the assignment)

- Reply detection via IMAP and automatic follow-up drafts.
- Dedicated sending domain with SPF, DKIM, DMARC and warm-up.
- Better ranking with feedback from replies.
- Multi-user accounts, quotas, background queues.
- Swap in a hosted LLM when budget allows.

---

## License

MIT