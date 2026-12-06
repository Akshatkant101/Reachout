# Data Sources & Seed Schema

## Seed Files

- `data/startups_seed.csv`
  Columns: `id, name, domain, sector, stage, city, description, why_work_here, source_url`
- `data/founders_seed.csv`
  Columns: `id, startup_id, name, role, college, past_companies, skills, bio, source_url, email, email_status, email_checked_at`

## Validation Rules (`data/build_db.py`)

- Startup rows without a non-empty `name` or valid `domain` are rejected and logged.
- Founder rows without a non-empty `name` or a valid matching `startup_id` are rejected and logged.
- `email_status` is normalized to `verified | likely | unverified`.

## Sourcing & Safety Policy

- Startups and founders are curated from public accelerator portfolios, public company pages, and public launch directories within each site's terms and `robots.txt`.
- Every record includes `source_url` for provenance.
- Until replaced with curated real records, the default seed rows are clearly marked `(Sample)` with reserved `.example` domains.
- Email verification (`data/find_emails.py`) performs syntax, MX lookup, and non-sending `SMTP RCPT` checks only; outgoing sends in the app remain strictly locked to `TEST_RECIPIENT`.
