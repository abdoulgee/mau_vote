-- One-time setup of a Supabase project for MAU VOTE (docs/DEPLOY-CLOUDFLARE.md).
-- Run in the Supabase dashboard → SQL Editor, BEFORE the first migration.
-- Replace the password below with a long random value first; it becomes
-- MV_DATABASE_URL's password on the VPS. Safe to run again (it re-applies).

-- 1. The runtime role the API connects as. It gets only the table privileges
--    each migration grants (the migrations run as `postgres`, the owner).
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'mv_app') THEN
    CREATE ROLE mv_app LOGIN PASSWORD 'CHANGE-ME-long-random-password';
  END IF;
END
$$;
GRANT CONNECT ON DATABASE postgres TO mv_app;
GRANT USAGE ON SCHEMA public TO mv_app;
REVOKE CREATE ON SCHEMA public FROM PUBLIC;
-- Supabase may keep extensions (citext, pg_trgm) in the `extensions` schema.
GRANT USAGE ON SCHEMA extensions TO mv_app;
ALTER ROLE mv_app SET search_path = public, extensions;

-- 2. Keep voter data away from Supabase's automatic REST/GraphQL API.
--    Supabase gives its public `anon` key (and signed-in `authenticated`
--    users) access to every new table in `public`. MAU VOTE never uses that
--    API: all access goes through FastAPI. Also switch the Data API off in
--    Project Settings → Data API.
REVOKE USAGE ON SCHEMA public FROM anon, authenticated;
-- (They may still see the schema through PUBLIC's default USAGE; that alone
-- reads nothing. The table, sequence and function revokes below do the work.)
REVOKE ALL ON ALL TABLES IN SCHEMA public FROM anon, authenticated;
REVOKE ALL ON ALL SEQUENCES IN SCHEMA public FROM anon, authenticated;
REVOKE ALL ON ALL FUNCTIONS IN SCHEMA public FROM anon, authenticated;
ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA public
  REVOKE ALL ON TABLES FROM anon, authenticated;
ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA public
  REVOKE ALL ON SEQUENCES FROM anon, authenticated;
ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA public
  REVOKE ALL ON FUNCTIONS FROM anon, authenticated;

-- 3. Check (run after the migrations too): this must return no rows.
SELECT grantee, table_name, privilege_type
FROM information_schema.role_table_grants
WHERE table_schema = 'public' AND grantee IN ('anon', 'authenticated');
