# Deploying MAU VOTE to a server

This guide takes a fresh Ubuntu 24.04 LTS server to a running MAU VOTE site with HTTPS, backups
and certificate renewal. Use it twice: first for a **staging** server that you rehearse on and
then wipe, and then for **production**. Day-to-day operation (election day, incidents, restore
drill) is in [RUNBOOK.md](RUNBOOK.md).

Every step was rehearsed on 2026-10-14 against the same compose file, locally under Podman,
except the parts that need a public domain: issuing a real Let's Encrypt certificate and mail
delivery.

## 1. What you need

- **A server.** Ubuntu 24.04 LTS, 2 vCPU, 4 GB RAM and 40 GB disk are enough for a department of
  a few thousand students. It needs a public IPv4 address and SSH access with a key.
- **A domain name** pointing at the server: an `A` record such as `vote.example.edu.ng`, and for
  staging `staging-vote.example.edu.ng`. Check it with `dig +short vote.example.edu.ng`.
- **An email address** for Let's Encrypt expiry notices.
- **On your own computer:** [age](https://age-encryption.org) to create the backup key, and this
  repository with `backend/.venv` installed (for the rehearsal in §8).

## 2. Prepare the server

Run as a user with `sudo`:

```sh
sudo apt-get update && sudo apt-get -y upgrade
sudo apt-get install -y unattended-upgrades age git openssl
sudo timedatectl set-ntp true          # opening and closing times depend on the clock

# Firewall: SSH, HTTP (certificate checks and redirect) and HTTPS only.
sudo ufw allow OpenSSH && sudo ufw allow 80/tcp && sudo ufw allow 443/tcp && sudo ufw enable
```

Docker publishes container ports past `ufw`. That is acceptable here because only Nginx
publishes any (80 and 443); PostgreSQL, Redis and the API are not reachable from outside.

Install Docker from Docker's own repository:

```sh
sudo install -m 0755 -d /etc/apt/keyrings
sudo curl -fsSL https://download.docker.com/linux/ubuntu/gpg -o /etc/apt/keyrings/docker.asc
echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.asc] \
https://download.docker.com/linux/ubuntu $(. /etc/os-release && echo "$VERSION_CODENAME") stable" \
  | sudo tee /etc/apt/sources.list.d/docker.list > /dev/null
sudo apt-get update
sudo apt-get install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
```

Create the account that runs the site, and its folders:

```sh
sudo useradd --create-home --shell /bin/bash mauvote
sudo usermod -aG docker mauvote
sudo mkdir -p /srv/mauvote /srv/backups /var/log/mauvote
sudo chown mauvote: /srv/mauvote /srv/backups /var/log/mauvote
sudo chmod 700 /srv/backups
```

Membership of the `docker` group is equivalent to root on this server, so give SSH access to
this account only to the people who run the server.

## 3. Get the code and configure it

```sh
sudo -iu mauvote
git clone <repository URL> /srv/mauvote && cd /srv/mauvote
cp .env.example .env && chmod 600 .env
```

Edit `.env`:

- `MV_APP_ORIGIN` is the site address, exactly: `https://vote.example.edu.ng` (no trailing slash).
- Give each secret its own value from
  `python3 -c "import secrets; print(secrets.token_urlsafe(48))"`.
- Keep a copy of `.env` in your password manager. Without `MV_VOTING_CODE_PEPPER` and
  `MV_DATA_ENCRYPTION_KEY`, a restored backup cannot check voting codes or two-factor sign-in.

## 4. HTTPS certificate

Nginx cannot start without a certificate, and Let's Encrypt needs Nginx running to check that
you control the domain. `deploy/tls.sh` handles both: it installs a temporary self-signed
certificate, starts Nginx, asks Let's Encrypt, then installs the real certificate and reloads
Nginx.

```sh
docker compose build
LE_AGREE_TOS=yes ./deploy/tls.sh issue vote.example.edu.ng you@example.edu.ng
```

`LE_AGREE_TOS=yes` means you accept the
[Let's Encrypt Subscriber Agreement](https://letsencrypt.org/repository/); read it first. If the
check fails, the DNS record is usually wrong or not yet visible, or port 80 is blocked.

## 5. Start the site

Migrations must run before the API and worker start:

```sh
docker compose up -d postgres redis
docker compose run --rm migrate
docker compose up -d
docker compose ps                       # every service running; postgres "healthy"
curl -s https://vote.example.edu.ng/api/health
```

Create the System Admin account; the command asks for the password:

```sh
docker compose run --rm api python -m app.cli create-admin --username admin
```

Sign in at `https://vote.example.edu.ng/login`. Admin pages stay locked until you set up
two-factor sign-in under **Profile & security**; it is required in production. Then create a
second admin account, kept for when a phone is lost.

## 6. Backups

On **your own computer** (not the server), create the backup key pair:

```sh
age-keygen -o mauvote-backup.key       # prints "Public key: age1..."
```

Store `mauvote-backup.key` in your password manager, plus a printed copy in a sealed envelope
with the department. The server only ever gets the public key (`age1...`). Take a first backup
by hand:

```sh
BACKUP_DIR=/srv/backups AGE_RECIPIENT=age1... ./deploy/backup/backup.sh
```

Arrange an off-site copy of `/srv/backups`, for example `rclone sync` to an S3 or Backblaze B2
bucket after each nightly run.

## 7. Scheduled jobs

```sh
sudo cp deploy/cron/mauvote /etc/cron.d/mauvote && sudo chmod 644 /etc/cron.d/mauvote
sudoedit /etc/cron.d/mauvote            # set AGE_RECIPIENT and MAILTO
```

This installs three jobs:

- nightly backup (02:30);
- certificate renewal check (twice a day);
- a daily audit anchor whose output cron mails to `MAILTO`.

Cron can only send mail if the server has a mail relay. `msmtp-mta`, configured with an SMTP
account, is the simplest. Without one, collect the anchor by hand after each election
(RUNBOOK.md §2).

## 8. Rehearse (staging only)

On the **staging** server, create a throwaway admin, then run the scripted election from your
own computer:

```sh
# on the staging server
docker compose run --rm api python -m app.cli create-admin --username rehearsal
# on your computer, from backend/
MV_REHEARSAL_PASSWORD='the password you just set' \
  .venv/bin/python scripts/rehearse_election.py https://staging-vote.example.edu.ng --yes-this-is-staging
```

The script runs a whole registry election in about a minute: it sets up two-factor sign-in,
creates a department, registers and votes five students, then closes, counts, verifies and
publishes. It checks every step and ends with `REHEARSAL PASSED`. It leaves test data behind,
so **never run it against production**.

Then run the restore drill on staging (RUNBOOK.md §5) with the real `age` key. This is the first
time decryption itself is exercised. After a full mock election by hand from a phone (see
[PILOT.md](PILOT.md)), wipe staging:

```sh
docker compose down -v                  # deletes all staging data
```

## 9. Go live

Repeat §2–§7 on the production server with the production domain, and do not run §8 there.
Then work through the pre-season checklist in RUNBOOK.md §1.

## Using Podman instead of Docker

Everything works with rootless Podman and `podman-compose` (`pip install podman-compose`), with
these differences:

- add `--profile tools` to `migrate` and `certbot` commands, or set
  `COMPOSE="podman-compose --profile tools"` for `deploy/tls.sh` and the backup scripts;
- rootless Podman cannot bind ports below 1024, so either set `MV_HTTP_PORT` and
  `MV_HTTPS_PORT` and forward 80 and 443 to them, or allow it with
  `sysctl net.ipv4.ip_unprivileged_port_start=80`.

## Updating the site

```sh
cd /srv/mauvote && git pull
docker compose build
docker compose run --rm migrate
docker compose up -d
```

Never update while an election is open (RUNBOOK.md). Take a backup first.
