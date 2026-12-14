# Security foundations

- Keep secrets in local environment files or a secret manager; commit only `.env.example`.
- Never expose Supabase service-role credentials to browser code.
- The frontend uses only the Supabase public anon/publishable key. The backend validates access-token signature, expiry, issuer, and `authenticated` audience.
- Profile IDs and organization ownership are derived from the verified token subject, never a client-supplied identity.
- Enforce tenant and role authorization on the backend, not only in the UI.
- Store private documents in non-public buckets and authorize every download.
- Validate file size, declared and detected type, and storage key before processing.
- Avoid logging document contents, credentials, or unnecessary personal data.
- Treat AI output as untrusted input: validate schemas, preserve source references, and require human review.
- Add security and tenant-isolation tests before exposing organization data.

Authentication and organization access checks are implemented. Validate key rotation and claims against the actual Supabase project before production. Rate limiting, retention policy, and a production security review remain outstanding.
