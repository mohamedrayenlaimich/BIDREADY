# Testing

From the repository root, run `.\scripts\run-tests.ps1`.

The script runs the backend pytest suite, Vitest frontend unit tests, and then performs a TypeScript check and Vite production build. Backend tests cover JWT signatures/claims, protected identity retrieval, organization membership and permissions, tenant isolation, database connectivity, and applying/checking migrations against temporary SQLite while preserving an existing organization row. Frontend tests cover Supabase session restoration, bearer-token attachment, registration/login form flows, protected routes, onboarding, and API error presentation. SQLite verification does not replace testing against the configured PostgreSQL/Supabase project.

Add focused tests with each feature, especially for tenant authorization, file validation, source references, and deterministic compliance rules.
