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

```bash
# 1. Clone and enter
git clone <your-repo-url> && cd reachout

# 2. Environment
cp .env.example .env        # fill in values, never commit .env

# 3. Local LLM
ollama pull qwen2.5:3b

# 4. Backend
cd backend && python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python ../data/build_db.py   # load seed data
uvicorn app.main:app --reload

# 5. Frontend (new terminal)
cd frontend && npm install && npm run dev
```

Optional local inbox: `docker compose up mailpit` (UI at http://localhost:8025).

### `.env.example`

```
DATABASE_URL=sqlite:///./reachout.db
OLLAMA_MODEL=qwen2.5:3b
SMTP_HOST=smtp.gmail.com
SMTP_PORT=587
SMTP_USER=
SMTP_PASS=
TEST_RECIPIENT=
USE_MAILPIT=true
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