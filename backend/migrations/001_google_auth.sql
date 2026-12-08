-- Additive only. Run once on the EXISTING UniOLX database; no seed or data reset.
BEGIN;
CREATE TABLE IF NOT EXISTS public.google_identities (
    google_subject TEXT PRIMARY KEY,
    user_id TEXT NOT NULL UNIQUE REFERENCES public.users(id) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS public.google_signup_challenges (
    google_subject TEXT PRIMARY KEY,
    email TEXT NOT NULL,
    college_id TEXT NOT NULL REFERENCES public.colleges(id) ON DELETE CASCADE,
    code_hash TEXT NOT NULL,
    expires_at TEXT NOT NULL,
    attempts INTEGER NOT NULL DEFAULT 0 CHECK (attempts >= 0),
    send_count INTEGER NOT NULL CHECK (send_count > 0),
    last_sent_at TEXT NOT NULL,
    window_started_at TEXT NOT NULL
);
ALTER TABLE public.google_identities ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.google_signup_challenges ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON public.google_identities, public.google_signup_challenges FROM PUBLIC, anon, authenticated;
COMMIT;
