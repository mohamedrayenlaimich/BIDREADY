# Deployment

The scaffold is not production-ready. Before deployment:

1. Select hosting for the static frontend, FastAPI service, PostgreSQL, and private object storage.
2. Configure secrets through the platform secret manager; do not deploy sample keys.
3. Configure exact frontend origins and HTTPS-only CORS.
4. Create and apply Alembic migrations.
5. Add authentication, organization authorization, upload limits, and tenant-isolation tests.
6. Configure durable background processing, monitoring, backups, retention, and recovery.
7. Build and deploy frontend and backend independently, then verify health and critical workflows.

Do not treat `/api/v1/health` as a readiness check for the database or storage provider.
