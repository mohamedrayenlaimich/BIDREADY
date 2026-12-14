# Development setup

## Prerequisites

- Node.js 20.19+ or 22.12+ and npm.
- Python 3.11+.
- PowerShell on Windows.

## Install

From the repository root, run `.\scripts\setup.ps1`. It installs frontend dependencies and creates `backend\.venv` before installing backend requirements.

If PowerShell's execution policy blocks local scripts, invoke them in a process-scoped PowerShell instance, for example:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\setup.ps1
```

This does not change the machine's persistent execution policy.

Copy `backend\.env.example` to `backend\.env` and set the Supabase project URL and PostgreSQL connection URL. Copy `frontend\.env.example` to `frontend\.env.local` and set the Supabase project URL and public anon/publishable key. Do not commit environment files or put service-role/JWT signing secrets in frontend configuration.

In the Supabase dashboard, enable the desired authentication provider and configure the local frontend URL as an allowed site/redirect URL. Email confirmation behavior follows the project Auth settings.

For local PostgreSQL, set `DATABASE_URL` to the local connection URL. Plain `postgresql://` URLs are normalized to psycopg 3. `SUPABASE_JWT_SECRET` is needed only for projects using legacy HS256 signing; modern ES256/RS256 keys are validated through the Supabase JWKS endpoint.

Apply migrations from the backend directory:

```powershell
.\.venv\Scripts\python.exe -m alembic upgrade head
```

## Run

Open two terminals in the repository root and run `.\scripts\start-backend.ps1` and `.\scripts\start-frontend.ps1`. Open the Vite URL shown in the frontend terminal. FastAPI docs are available at `http://127.0.0.1:8000/docs`.

The liveness endpoint works without PostgreSQL. Profile and organization API calls require Supabase and PostgreSQL configuration. `/api/v1/health/ready` checks database connectivity. No local database or Docker setup is included.
