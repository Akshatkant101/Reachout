# Architecture & Implementation Decisions

This document records architectural choices made for the final Reachout build.

1. **PostgreSQL + pgvector & Alembic Migrations**:
   - Production and local Docker use PostgreSQL with `pgvector` (`vector(384)` columns on `startups`, `founders`, and `users`).
   - Managed via SQLAlchemy 2 + Alembic (`backend/alembic/versions/0001_initial_pgvector.py`), which runs `CREATE EXTENSION IF NOT EXISTS vector`.
   - `matcher.py` computes semantic similarity directly in SQL via `Founder.embedding.cosine_distance(user.embedding)` on PostgreSQL.
   - `models.py` uses `Vector(384).with_variant(JSON, "sqlite")` so isolated `pytest` runs can use temporary SQLite databases without touching any hosted PostgreSQL instance.
2. **Ordered LLM Fallback Chain (`LLM_PROVIDER_ORDER`)**:
   - `backend/app/services/llm.py` supports an ordered comma-separated `LLM_PROVIDER_ORDER` (e.g. `ollama,groq` locally or `groq,ollama` on hosted deployments), supporting `ollama` (`OLLAMA_URL`, `OLLAMA_MODEL`) and `groq` (`LLM_BASE_URL`, `LLM_API_KEY`, `LLM_MODEL` OpenAI-compatible).
   - Unconfigured providers (e.g. `groq` with an empty `LLM_API_KEY`) are skipped without error.
   - Retries HTTP 429/5xx up to 2 times with backoff (honoring `Retry-After`), repairs/retries invalid JSON once, and falls back to the next provider before finally falling back to the deterministic `"Basic draft: AI model unavailable"` template. `LLM_API_KEY` is never logged or returned by any endpoint.
3. **Embeddings**:
   - `backend/app/services/embeddings.py` uses `sentence-transformers` (`all-MiniLM-L6-v2`, preferring local cache) and falls back to deterministic 384-d hashed vectors if HuggingFace is unreachable.
4. **Email Safety Lock & Providers**:
   - `backend/app/services/mailer.py` supports `EMAIL_PROVIDER=mailpit` (local `localhost:1025`) or `EMAIL_PROVIDER=smtp` (Gmail SMTP port `587` with `STARTTLS`).
   - `TEST_RECIPIENT` is mandatory, and any attempt to send to another address raises `ValueError`. SMTP authentication and network errors are mapped to `MailerDeliveryError` and surfaced as clear HTTP 502 messages in the UI.
5. **Email Finder (`email_finder.py` & `data/find_emails.py`)**:
   - Generates candidate patterns (`first@`, `first.last@`, `f.last@`, `first_last@`), validates syntax, resolves MX records via `dnspython`, and runs non-sending `SMTP RCPT` probes with catch-all detection.
   - Never sends any message during probing, and safely times out to `unverified` when port 25 is blocked.
6. **Seed Data & Validation**:
   - `data/build_db.py` validates required `name` and `domain` on startups and `name` + `startup_id` on founders, rejects invalid rows, and prints a load/reject summary.
