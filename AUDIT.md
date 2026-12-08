# Audit and validation — corrected local normal-mode release

Source: supplied UniOLX-redesigned (1).zip. The archive did not contain the previously suggested proxy or startup changes, nor a private `.env`.

Findings/fixes:
- Previously the backend did DDL and default-college inserts on startup and health requests. A new transactional schema version migration (`init_db`) performs this once; startup and health check only readiness. No skipping database readiness. Connection timeout 10s, SQL statement timeout 30s, lock timeout 10s.
- Moved all default colleges before foreign key hardening; run parameterless multi-statement SQL without an empty parameter sequence. Existing user data retained. Added missing avatar and images columns.
- Real frontend uses same-origin API calls; production entrypoint serves compiled React and API from port 8000. Development-only demo mode requires explicit opt-in. Removed cached demo-user authentication fallback and fake AI refinement fallback. Production refuses DEV_MODE=true and weak default JWT secret.
- Listing retrieval had one additional PostgreSQL connection per listing; reuse connection and seller/college cache. Normalize legacy seed categories/conditions to UI labels, apply client filters in real mode. Photos uploaded via device are read and persisted, not substituted with unrelated stock photos. Seed data without images uses placeholder displays.
- Seed now reports progress, requires explicit sample-data flag, does not overwrite existing listing IDs or create fixed-password admin/seller accounts. Old synthetic accounts are not automatically modified.
- Original code's live chat was periodic HTTP polling; mock socket was demo-only. Added JWT-authenticated WebSocket change notifications on message send with polling fallback, single-worker scope. No payment features added; original PIN trades retained.
- OTP failed-attempt writes now commit before error, blocked attempts cannot use correct code until a new OTP, resend window resets, password salt random, unverified auth blocked, institutional suffix boundary checked. Existing hashes remain compatible.
- Removed leftover visible Campus Mart strings and fake password-recovery success behavior. Internal local-storage keys remain for compatibility. AI index is still the legacy JSON index; new listing synchronization is not implemented.

Validation performed in this environment:
- Python compileall: pass.
- 51 TypeScript/TSX files (including vite config) transpile syntax check using installed TypeScript: 0 syntax diagnostics. This is not full type checking or bundling.
- 33 original auth/OTP/chat/trade unit tests passed using their existing fake DB implementations. The unavailable psycopg import was shimmed in a separate test harness (which raises if an actual DB connection is attempted); the shipped source is not shimmed.
- 1 additional ASGI smoke test passed with a temporary placeholder HTML file and mocked DB readiness/authentication: root static routing, API health, protected API 401, Swagger, WebSocket ready/change event and invalid token rejection. Not an end-to-end browser test or real PostgreSQL/identity test.
- Dependency installation attempted: npm offline cache missing required dependencies, registry DNS unavailable, psycopg unavailable via pip; LangChain/Chroma and PostgreSQL server not installed. Cannot run actual npm production build, full AI tests, PostgreSQL migrations or live Supabase, Brevo, browser or two-user chat integration here. These are pending on your system. No real external credentials were supplied.
- Local single-origin production is the target; existing remote hosting workflows have not been validated and are not a substitute for these local instructions.

Use RUN-WINDOWS.md for the exact startup commands. Do not treat this as a fully production-security-audited public deployment.
