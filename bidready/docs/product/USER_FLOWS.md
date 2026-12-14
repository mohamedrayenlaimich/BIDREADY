# User flows

## Account and organization onboarding

1. A user registers or signs in through Supabase Auth.
2. The browser restores and persists the Supabase session, and sends its access token as a bearer token to BidReady APIs.
3. The backend verifies the token and creates or refreshes the profile using the verified Supabase subject.
4. The user submits the company name, legal identifier, industry, business address, contact email, and phone number.
5. The backend creates an organization and owner membership, recording an audit event.
6. The owner is redirected to the protected dashboard.

## Initial tender flow

1. A user creates or joins an organization.
2. The user records a tender and its submission deadline.
3. Tender documents are uploaded to private storage.
4. Processing status is visible while documents are extracted.
5. The user reviews each extracted requirement and its source reference.
6. The user links existing company evidence or records a gap.
7. The team reviews compliance status and exports a report.

## Safety and failure states

- Invalid or unsupported uploads are rejected with a clear reason.
- Processing failures remain visible and can be retried.
- AI-suggested requirements and evidence matches remain reviewable.
- Users cannot access another organization's tenders or private files.

The flows describe intended behavior; those product workflows are not implemented in the initial scaffold.
