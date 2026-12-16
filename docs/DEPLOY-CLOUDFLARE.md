# Deploying with Cloudflare + a VPS + Supabase

This is the split setup. For everything on one server, see [DEPLOY.md](DEPLOY.md).

```
Browser ──► vote.example.edu.ng          Next.js on Cloudflare Workers
               │  /api/*, /media/*  (rewrite in frontend/next.config.ts)
               ▼
            api.example.edu.ng           VPS: Nginx → FastAPI (4 workers) + worker + Redis
               │                         photos on the VPS disk (media volume)
               ▼
            Supabase                     PostgreSQL
```

The browser only ever talks to the Cloudflare domain. Login cookies are
`SameSite=Strict` and stay on that domain. The Worker forwards API calls to
the VPS. Each forwarded call carries the visitor's IP and a shared secret
(`MV_PROXY_SECRET`), so rate limits still apply per visitor and not to all of
Cloudflare at once.

Put the VPS and Supabase in the same region (for example a VPS in Germany
and Supabase `eu-central-1`). The API queries the database many times per
request, so a long distance between them slows every call. The Worker runs at
the Cloudflare location closest to each visitor and needs no region.

## 1. Supabase

1. Create a project. Choose a region near your VPS and save the database password.
2. **SQL Editor:** paste [deploy/supabase/setup.sql](../deploy/supabase/setup.sql) and
   replace `CHANGE-ME-long-random-password` with a long random password. That is
   the password of `mv_app`, the limited role the API uses. Run the script. The
   check at the end must return no rows.
3. **Project Settings → Data API:** switch the Data API off. MAU VOTE never uses
   it, and the script has already taken its access to your tables away.
4. **Connect:** copy the connection details.
   - If your VPS has IPv6, use the **Direct connection**
     (`db.<ref>.supabase.co:5432`).
   - Otherwise use the **Session pooler** (port 5432; the user name becomes
     `mv_app.<ref>` / `postgres.<ref>`).
   - Do not use the transaction pooler (port 6543).
   - End the URLs with `?sslmode=verify-full&sslrootcert=/etc/ssl/certs/supabase-ca.crt`.
     The connection is then checked against Supabase's root certificate
     ([deploy/supabase/prod-ca-2021.crt](../deploy/supabase/prod-ca-2021.crt),
     mounted by `compose.api.yaml`).
   - If the password contains `@ : / ? # &`, write it percent-encoded (`@` → `%40`).
5. Use a paid plan for real elections. Free projects pause after a week without
   activity and have no backups you can download.

## 2. The VPS (API)

Follow [DEPLOY.md](DEPLOY.md) §2 to prepare the server (Docker, firewall, user).
Then:

```sh
git clone <your repo> /srv/mauvote && cd /srv/mauvote
cp deploy/api.env.example .env        # fill it in; keep MV_PROXY_SECRET for Cloudflare
export COMPOSE="docker compose -f compose.api.yaml"

$COMPOSE build
$COMPOSE run --rm migrate             # creates the tables in Supabase (as postgres)
LE_AGREE_TOS=yes deploy/tls.sh issue api.example.edu.ng you@example.edu.ng
$COMPOSE up -d
$COMPOSE run --rm api python -m app.cli create-admin --username admin
```

Run step 3 of `setup.sql` again in Supabase. It should still return no rows.

Checks:

- `curl https://api.example.edu.ng/api/health` → `{"status":"ok"}`
- `https://api.example.edu.ng/` → 404. Pages are served by Cloudflare, not here.

Notes:

- **DNS:** `api.example.edu.ng` is an A/AAAA record pointing to the VPS. It can
  be proxied (orange cloud) with SSL set to "Full (strict)", or DNS only.
- **Database connections:** the API has 4 workers and there is 1 worker
  process, so at most 5 × (`MV_DB_POOL_SIZE` + `MV_DB_MAX_OVERFLOW`) = 25 with
  the defaults. Stay well under your Supabase plan's connection limit.
- **Photos** are saved on this server in the `media` volume, and Nginx serves
  them at `/media/`. Back them up (§5).

## 3. Cloudflare (web app)

The web app runs as a **Cloudflare Worker**, built with
[`@opennextjs/cloudflare`](https://opennext.js.org/cloudflare). (Cloudflare
*Pages* only serves static files, and every page here is rendered per request.)
The settings are in [frontend/wrangler.jsonc](../frontend/wrangler.jsonc).
The Worker is about 1.3 MiB compressed, which fits the free plan's 3 MiB limit.

Your domain's DNS must be on Cloudflare.

**Option A: deploy from your computer**

```sh
cd frontend
npx wrangler login
npx wrangler secret put MV_PROXY_SECRET        # paste the value from the VPS .env
API_INTERNAL_URL=https://api.example.edu.ng npm run cf:deploy
```

**Option B: deploy on every push (Workers Builds)**

1. Cloudflare dashboard → **Workers & Pages → Create → Import a repository**.
2. **Root directory:** `frontend`.
   - **Build command:** `npx opennextjs-cloudflare build`
   - **Deploy command:** `npx opennextjs-cloudflare deploy`
3. **Settings → Build → Variables:** add `API_INTERNAL_URL` =
   `https://api.example.edu.ng` (and `NEXT_PUBLIC_TURNSTILE_SITE_KEY` if you use
   Turnstile). These are needed **at build time**, because the `/api` rewrite is
   fixed when the app is built.
4. **Settings → Variables and Secrets:** add `MV_PROXY_SECRET` as a **Secret**,
   with the same value as in the VPS `.env`.

**Then, either way:**

- **Settings → Domains & Routes → Add custom domain:** `vote.example.edu.ng`.
  That exact address must be `MV_APP_ORIGIN` on the VPS.
- `MV_CLIENT_IP_HEADER=cf-connecting-ip` is already set in `wrangler.jsonc`.
  Cloudflare sets that header to the visitor's IP, and nobody can fake it.
- If you change `API_INTERNAL_URL`, build and deploy again.

**Known risk:** in Next.js 16 the request filter (`src/proxy.ts`: CSP nonce,
login redirect, passing on the visitor IP) runs as "Node.js middleware". The
Cloudflare adapter marks that as **experimental**. It passed the local Worker
test (`npm run cf:preview`), but run the checks in §4 after every Next.js or
adapter upgrade.

## 4. Check it end to end

1. Open `https://vote.example.edu.ng/login` and sign in as the admin.
2. Open **Admin → Audit log**. The login entry must show **your** IP address, not
   an address owned by Cloudflare. If it shows Cloudflare's address,
   `MV_PROXY_SECRET` differs between the Worker and the VPS.
3. Upload a candidate photo and check that it appears on the ballot preview
   (the photo travels Worker → VPS `/media/`).
4. Rehearse a full election as in [DEPLOY.md](DEPLOY.md) §8, against a staging
   copy (a second Supabase project + a second Worker).

## 5. Backups and scheduled jobs

Install [deploy/cron/mauvote](../deploy/cron/mauvote) as in DEPLOY.md §7, with
these changes for this setup:

- Every `docker compose` becomes `docker compose -f compose.api.yaml`, and
  `tls.sh` / `backup.sh` get `COMPOSE="docker compose -f compose.api.yaml"`.
- `backup.sh` also needs `MV_BACKUP_DATABASE_URL` (see
  [deploy/api.env.example](../deploy/api.env.example)). It then dumps the
  database from Supabase with `pg_dump` and backs up the photo volume from this
  server. Both files are encrypted with `age` as before.
- `restore-drill.sh` restores into a local PostgreSQL container and does not
  work with this setup. To test a restore, create a scratch Supabase project
  (or a local PostgreSQL) and restore the dump there with `pg_restore`.

Supabase's own daily backups are a second copy. They do not replace these
backups, which are encrypted and stored somewhere you control.

## Updating

```sh
cd /srv/mauvote && git pull
docker compose -f compose.api.yaml build
docker compose -f compose.api.yaml run --rm migrate
docker compose -f compose.api.yaml up -d
```

With Workers Builds, the web app redeploys by itself when you push to the
production branch; otherwise run `npm run cf:deploy` again. **Update the API before the web app** whenever a change touches
both, and never during a live election.
