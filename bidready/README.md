# BidReady

BidReady is a procurement workspace foundation for organizing tenders, documents, requirements, and compliance work.

## Requirements

- Node.js 20.19+ or 22.12+
- Python 3.11+
- Supabase project for real registration and login
- Supabase PostgreSQL or a local PostgreSQL database

## Quick start (Windows PowerShell)

From the `bidready` directory:

```powershell
.\scripts\setup.ps1
```

In separate terminals:

```powershell
.\scripts\start-backend.ps1
.\scripts\start-frontend.ps1
```

The frontend is served by Vite. The backend health endpoint is available at
`http://127.0.0.1:8000/api/v1/health`.

## Supabase and database setup

Copy `backend/.env.example` to `backend/.env` and set `SUPABASE_URL` and a
PostgreSQL `DATABASE_URL`. Copy `frontend/.env.example` to
`frontend/.env.local` and set the same Supabase project URL plus its public
anon/publishable key. Never put the service-role key or JWT signing secret in
frontend configuration.

Apply database migrations from `backend`:

```powershell
.\.venv\Scripts\python.exe -m alembic upgrade head
```

Supabase Auth handles browser registration, login, and session persistence. The
backend verifies bearer tokens and stores application profiles keyed by the
verified Supabase user UUID.

To run the backend tests and build the frontend:

```powershell
.\scripts\run-tests.ps1
```

See [docs/development/SETUP.md](docs/development/SETUP.md) for environment and troubleshooting details.

## Current scope

This repository contains Supabase browser authentication, backend JWT
verification, tenant-scoped organization APIs, company onboarding, SQLAlchemy
models, and Alembic migrations. Phase 3 includes organization-scoped tender
CRUD/search/status tracking and a private document library for company evidence
and tender attachments. Documents are validated server-side and downloaded
through authenticated API routes; public Storage URLs are not exposed. Phase 4
adds PDF, DOCX, and XLSX extraction, evidence-backed deterministic requirement
detection, tenant-scoped analysis and review APIs, and a persisted background
job queue. Extracted requirements start as `NEEDS_REVIEW`; only a human can
verify, reject, or edit them.

Phase 5 adds tenant-scoped compliance assessments that match tender requirements
against private company documents. Matches are suggestions;
`SATISFIED` requires a human-accepted, current document and a verified tender
requirement.

The latest migration is `c57be2d94a61`, following `f4a91d2c7b10`. It adds
compliance assessment, review, and report history, and extends the existing
compliance and evidence tables without deleting existing records. Its downgrade
refuses to proceed while Phase 5 compliance data exists. Apply migrations after
configuring a valid PostgreSQL connection.

The configured Supabase Storage bucket must be private and allow PDF, DOCX,
and XLSX files up to 20 MiB. The live development project has been provisioned
with these restrictions. For another project, create/configure the bucket in
Supabase Storage before enabling uploads; keep its service-role key backend-only.

## Tender analysis

Start the API and frontend using the commands above, then start the separate
analysis worker in another PowerShell terminal:

```powershell
Set-Location .\backend
.\.venv\Scripts\python.exe -m app.jobs.analysis_worker
```

The default classifier is deterministic and does not send documents or
excerpts to an external service. OCR is attempted only when `OCR_ENABLED=true`
and Tesseract is installed; otherwise scanned PDFs that need OCR fail with an
explicit error. An OpenAI-compatible classifier is optional and disabled by
default. Enabling `AI_PROVIDER_ENABLED=true` **and**
`AI_DATA_SHARING_CONSENT=true` explicitly permits sending detected tender
excerpts to the configured `AI_PROVIDER_URL` and `AI_PROVIDER_MODEL`. Review
the provider's privacy terms first; configure `AI_PROVIDER_API_KEY` only when
needed, and keep it backend-only. Provider output is validated against source
evidence; it cannot add unsupported requirements.

## Compliance review

Open a tender's details and run **Run compliance check** to compare its
requirements with company documents. The deterministic matcher uses document
category, names, descriptions, extracted text, known terminology, company
identity text, and expiry metadata. PDF, DOCX, and XLSX contents are extracted
locally through the existing document pipeline. OCR follows `OCR_ENABLED` and
uses local Tesseract only when enabled and installed; partial or failed
extraction is reported and keeps results in review. Compliance matching does
not call an LLM or send private company documents to an external provider.

Reviewers can accept/reject candidates, associate company documents, mark
requirements missing or not applicable, confirm expired evidence, and save
notes. The downloadable PDF includes the evidence and review history with a
legal-certification disclaimer. Each run is synchronous and bounded to 50
company documents, 100 MiB of downloaded files, and 10 million extracted text
characters; larger libraries need to be reduced before running the check.
Matching scores are suggestions and do not establish eligibility.

Run the backend and frontend automated tests with:

```powershell
Set-Location .\backend
.\.venv\Scripts\python.exe -m pytest
Set-Location ..\frontend
npm.cmd test -- --pool=threads --maxWorkers=1
npm.cmd run build
```
