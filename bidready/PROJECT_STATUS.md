# Project status

## Phase 2: authentication and tenant-isolation gate

### Implemented

- Supabase browser authentication, session restoration, token refresh, and protected routes.
- Backend JWT signature, issuer, audience, expiration, and subject validation.
- Organization onboarding, owner membership, organization CRUD, member listing, and role-based authorization.
- Tenant-scoped data access; non-members receive 404 for private organization resources.
- A bounded 30-second JWT clock-skew allowance fixes Supabase `iat` values observed about 5.8 seconds ahead of backend time. Cryptographic and claim validation remain enabled.

### Live verification completed in the preceding Phase 2 run

- A real Supabase account authenticated successfully: `GET /api/v1/auth/me` returned **200**.
- `GET /api/v1/organizations/current` returned **200**; the creator had the owner role. The same organization persisted after a browser refresh.
- A distinct verified account authenticated successfully but had no organization (`GET /api/v1/organizations/current` returned **404**). It also received **404** when requesting the first account's private organization details.
- Repeated `invalid_token_claims` 401 responses stopped after the clock-skew correction.

The second account did not have its own organization created because no separate organization details were supplied. The tested 404 still confirms that a non-member cannot retrieve the first organization's private details.

## Phase 3: tenders and documents

### Implemented and automated-tested

- Organization-scoped tender create, list/search/filter, detail, update, and delete APIs.
- Tender fields include title, reference, authority, description, publication/deadline dates, optional budget/currency/source URL, and status.
- Responsive tender list, create, and detail/edit pages are connected to protected routes. The dashboard now reads organization and tender data rather than displaying a false “not configured” message.
- Organization-scoped company evidence and tender-document APIs for listing, uploading, metadata retrieval, secure download, and deletion.
- Upload validation enforces PDF/DOCX/XLSX extension, MIME and content signature; safe filenames; non-empty files; a 20 MiB maximum; and bounded office-archive contents.
- Company-document category, description, issue date, and expiration date metadata are supported. Legacy category values remain listable.
- Tenant and role checks are performed by the backend. Organization IDs and storage paths are not accepted from clients or returned in document responses.
- Documents are downloaded through authenticated API responses with `private, no-store` and `nosniff` headers. No public object URLs are returned.
- Frontend document library supports company/tender uploads, filters, expiry display, secure downloads, delete confirmation, and loading/error/empty states.
- Additive Alembic revision `e1230a6b93c4` adds tender metadata, document metadata, indexes, and new tender statuses. Existing tender status values and records are preserved; downgrade refuses while new statuses are in use.

### Automated verification

- Backend: **38 passed** (`pytest`), including CRUD, roles, tenant isolation, file validation, private download behavior, legacy metadata, and migration preservation.
- Frontend: **24 passed** (`npm.cmd test`), including auth, onboarding, tender filtering/deletion/creation, and document upload validation.
- TypeScript check and production build: **passed**. Vite reports a non-blocking advisory that the main bundle exceeds 500 kB.
- Backend test output includes four upstream/deprecation warnings (Starlette/httpx and deprecated 422 status naming).

### Live checks

- Local backend health and readiness endpoints: **HTTP 200**.
- Local Vite frontend: **HTTP 200**.
- The configured Supabase project initially had no Storage buckets. The configured documents bucket was created as **private**, with a 20 MiB limit and PDF/DOCX/XLSX MIME restrictions; the bucket settings were read back and verified.
- No live tender or document was created or uploaded. The live PostgreSQL database was not migrated in this phase; do not assume production data reflects the new schema.
- Authenticated Phase 2 live results above were verified before Phase 3 implementation; the new Phase 3 CRUD endpoints have not been exercised against live PostgreSQL or Storage.

## Phase 4: evidence-backed tender analysis

### Implemented

- PDF extraction with PyMuPDF, including page numbers and detected table content; DOCX extraction with headings, paragraphs, and tables in document order; XLSX extraction with worksheet names and rows.
- Empty documents are rejected. Scanned PDFs require Tesseract OCR when no usable text is present; if OCR is unavailable or fails, the analysis job reports an explicit error rather than succeeding with empty content.
- Deterministic requirement detection and categorization for administrative, technical, financial, eligibility, legal, submission, and evaluation topics. Persisted requirements must contain an exact source excerpt; page numbers are only supplied for PDFs.
- Optional OpenAI-compatible classification is disabled by default and requires both `AI_PROVIDER_ENABLED=true` and `AI_DATA_SHARING_CONSENT=true`. The provider is only given detected excerpts and its response is schema/index validated. No external provider has been tested.
- Durable database-backed jobs are processed by a separate polling worker. Active duplicate jobs are prevented, transient storage errors retry once, and abandoned processing jobs are recovered after one hour; a second worker interruption marks the job failed.
- Tenant-scoped analysis, status, report, requirements, editing, verification, rejection, and needs-review endpoints. Review operations require reviewer-level access. New results start as `NEEDS_REVIEW`, and verification checks the persisted source excerpt.
- Tender details now include a document and analysis panel with status polling, category filtering, confidence/review badges, evidence excerpts and page references, secure source downloads, and human review/edit actions.
- Additive Alembic revision `f4a91d2c7b10` adds `tender_analyses`, `extraction_jobs`, `document_extractions`, `requirement_evidence`, and requirement metadata without deleting existing records.
- `README.md` documents the worker command, provider consent/privacy configuration, tests, and setup.

### Automated verification

- Backend: **49 passed**, including synthetic PDF/DOCX/XLSX extraction, PDF tables, evidence validation, job lifecycle/recovery, cross-tenant access denial, and migration preservation.
- Frontend: **28 passed**, including analysis status, category filtering, evidence display, start workflow, and human review/edit actions.
- TypeScript check and production build: **passed**. Vite reports a non-blocking advisory that the main bundle exceeds 500 kB.
- Backend tests report five upstream/deprecation warnings (Starlette/httpx and deprecated 422 status naming).

### Live status and limitations

- Phase 4 has **not** been live-tested against the configured PostgreSQL database, Supabase Storage, real tender documents, OCR, or an external AI provider. The new migration has not been applied to the live database.
- No real tender documents were submitted to an AI service. The default rules classifier is local and does not send documents externally.
- DOCX/XLSX page numbers are unavailable and remain null. OCR depends on Tesseract being installed on the backend host.
- Results are evidence-backed candidates, not legal advice or a determination of compliance; human validation is required.
- Before using Phase 4 on a live environment, configure and apply migrations, start both API and worker, confirm the Storage bucket is private, then test with user-approved non-sensitive tender files.

## API endpoints

- Auth: `GET /api/v1/auth/me`
- Organizations: `POST /api/v1/organizations`, `GET /api/v1/organizations/current`, `PATCH /api/v1/organizations/current`, `GET /api/v1/organizations/current/members`, `POST /api/v1/organizations/current/members`, `GET /api/v1/organizations/{organization_id}`
- Tenders: `GET/POST /api/v1/tenders`, `GET/PATCH/DELETE /api/v1/tenders/{tender_id}`
- Documents: `GET /api/v1/documents`, `POST /api/v1/documents/upload`, `GET /api/v1/documents/{document_id}`, `GET /api/v1/documents/{document_id}/download`, `DELETE /api/v1/documents/{document_id}`
- Analysis: `POST /api/v1/tenders/{tender_id}/analyze`, `GET /api/v1/tenders/{tender_id}/analysis`, `GET /api/v1/analysis/jobs/{job_id}`, `GET /api/v1/tenders/{tender_id}/requirements`, `PATCH /api/v1/requirements/{requirement_id}`, `POST /api/v1/requirements/{requirement_id}/validate`, `POST /api/v1/requirements/{requirement_id}/reject`, `POST /api/v1/requirements/{requirement_id}/needs-review`, `GET /api/v1/tenders/{tender_id}/analysis/report`

## Remaining limitations and manual steps

- Apply Alembic migrations to the intended PostgreSQL environment before using the new tender/document APIs there.
- Live-test tender create/update/delete and document upload/download using user-approved test data and a user-provided file. Automated document tests use isolated in-memory storage.
- To repeat tenant isolation with two separately organized tenants, create the second organization's workspace with its real company data and then repeat the access-denial check.
- Compliance scoring, AI recommendations beyond excerpt classification, email invitations, and multi-organization switching remain unimplemented.
- The workspace directory is not a Git repository, so Git could not report a tracked/untracked diff.

## Run commands (Windows PowerShell)

From the project directory, in separate terminals:

```powershell
Set-Location .\backend
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

```powershell
Set-Location .\frontend
npm.cmd run dev -- --host 127.0.0.1
```

For asynchronous analysis, start this in another terminal:

```powershell
Set-Location .\backend
.\.venv\Scripts\python.exe -m app.jobs.analysis_worker
```

Verification:

```powershell
Set-Location .\backend
.\.venv\Scripts\python.exe -m pytest
```

```powershell
Set-Location .\frontend
npm.cmd test -- --pool=threads --maxWorkers=1
npm.cmd run build
```

Apply the database migration only to the intended configured database:

```powershell
Set-Location .\backend
.\.venv\Scripts\python.exe -m alembic upgrade head
```
