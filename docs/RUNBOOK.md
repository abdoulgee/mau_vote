# MAU VOTE operations runbook

This runbook is for the **System Administrator** who runs the server, and for the department
**ELCOM** on election day. Each section says who acts. Commands assume you are on the server,
in the directory that holds `compose.yaml` and `.env`. Replace `docker compose` with
`podman compose` if that is what the server uses.

Operator commands all take the form `docker compose exec api python -m app.cli <command>`. The
examples below shorten this to `cli <command>`:

| Command | Purpose |
|---|---|
| `cli create-admin --username NAME` | Create a System Admin account |
| `cli issue-reset-link --username NAME` | One-time password link (for a locked-out admin) |
| `cli reset-totp --username NAME` | Turn off two-factor sign-in for someone who lost their phone |
| `cli verify-audit-chain` | Recompute the audit log hash chain |
| `cli audit-anchor` | Print the newest audit hash, to record off the server |
| `cli verify-results` | Re-check every counted election's ballots against its results |

---

## 1. Before an election season (System Admin, once per season)

- [ ] **Restore drill passes** (§5). An untested backup does not count as a backup.
- [ ] Nightly backups are running and the off-site copy is recent: check the dates in
      `/srv/backups` and in the off-site bucket.
- [ ] Your own account has two-factor sign-in turned on, and a second admin account exists in
      case your phone is lost.
- [ ] `cli verify-audit-chain` prints `Audit chain OK`.
- [ ] Server clock is synchronised (`timedatectl` shows `System clock synchronized: yes`).
      Opening and closing times depend on it.
- [ ] TLS certificate is valid for at least another 30 days.
- [ ] Every department that will vote is active, and its ELCOM account can sign in.
- [ ] **Settings → Default matric number format** (and any department-specific format) accepts
      real matric numbers from every department that will vote. A format cannot be changed while
      an election that uses it is scheduled or open, so check it before scheduling.

## 2. Election day

### Before voting opens (ELCOM)

1. Check the election's **Overview** tab: status `SCHEDULED`, with the opening and closing times
   you announced.
2. Registry mode: check the **Voters** tab. Every approved student has received their voting
   code. A student who lost theirs must come to the ELCOM in person: on the **Voters** tab, find them and use **New code** after checking their ID. The old code stops working and the reissue is audited.
3. Share the public election link (`/e/<slug>`) with students.

### While voting is open

- **ELCOM** watches turnout on the Overview tab. Nobody, not even the System Admin, can see
  any count before voting closes. That is by design.
- **System Admin** keeps an eye on:
  - `docker compose ps`: every service `running`/`healthy`.
  - `docker compose logs --since 10m worker`: one tick every interval, with no repeated errors.
  - **Reports → Oversight report** for unusual patterns (many failed code attempts, possible
    ghost voters).
- A student says "it says I already voted, but I didn't": take their matric number and tell the
  ELCOM. The oversight report and the rejected-attempt counts show whether someone else used it.
  The platform cannot undo a cast vote, because ballots carry no identity. Treat it as a
  possible stolen code and handle it under the department's election rules.

### Closing and results (ELCOM)

1. Voting closes automatically at the closing time. **Close voting early** exists, but it
   needs a reason and cannot be undone.
2. Within a minute the worker seals and counts the ballots, and the status becomes
   `RESULTS_PENDING`. Open the **Results** tab (refresh if it says the count is in progress).
3. **Verify results**: the system recounts every ballot and must reproduce the same numbers.
   A tie is not decided by the platform. Resolve it under the department's rules and write how
   in the verification note.
4. **Publish results**. Published results can never be changed.
5. Use **Print / Save as PDF** for the notice board. The printout carries the result hash that
   anyone can compare with the public results page.

### After publication (System Admin)

- Run `cli audit-anchor` and record the printed hash somewhere off the server: an email to
  yourself and the ELCOM chair, or a printed register. If anyone later truncates the audit log,
  it will no longer end at that hash.
- Run `cli verify-results`. Every election should print `OK`.

---

## 3. Incidents

### 3.1 The site is down during voting

The aim is to restore service, then give students back the time they lost.

1. **System Admin:** find the cause. Run `docker compose ps`, then
   `docker compose logs --since 30m api worker postgres`.
2. **If the closing time is close or has already passed, stop the worker first:**
   `docker compose stop worker`. The worker closes an election automatically at its closing
   time, and an election can only be extended while it is still open.
3. Bring the service back:
   - **Containers only:** `docker compose up -d postgres redis api web nginx`.
   - **The database is damaged or the server is lost:** restore from the latest backup (§5,
     the same steps as the drill, but into `mauvote` on the new server).
4. Run `cli verify-audit-chain`. For a restored database, also check that no ballot was half
   written: the vote count must equal the number of voters marked as voted. The worker checks
   this automatically before counting, and `cli verify-results` checks it after counting.
5. **ELCOM:** on the Overview tab, **Extend voting** by at least the length of the outage, and
   announce the new closing time to students. The extension is recorded in the audit log.
6. **System Admin:** start the worker again with `docker compose up -d worker`.

If the outage lasted so long that a fair extension is impossible (voting can last at most 14
days in total), cancel the election (§3.3) and hold it again.

### 3.2 An ELCOM account may be compromised

Signs: unexpected sign-ins or setting changes in the department's audit log, or the committee
reports a leaked password.

1. **System Admin:** go to Departments → the department, then **Reset password**. The old
   password stops working immediately and every signed-in device is signed out. Hand the new
   one-time link privately to the committee chair, not through a group chat.
2. Review the department's audit log for what the account did since the suspected leak.
3. Voting itself is not affected: the account cannot see or change ballots, and cannot see
   counts while voting is open. If the account changed something that matters, for example it
   closed voting early, decide with the department whether the election stands (§3.3).

### 3.3 The election's integrity is in doubt: cancel it

Cancelling is final and is recorded with the reason. It is possible before publication.

- **ELCOM or System Admin:** Elections → the election, then **Cancel election**, and give the
  reason. No results are ever produced for a cancelled election. Create a new election to
  re-run the vote.

### 3.4 "Results were not counted: integrity check failed"

The worker refused to count because the ballots do not match the voters marked as voted, or
some ballots are malformed. **Do not announce any result.**

1. **System Admin:** stop the worker with `docker compose stop worker`. Take an immediate
   backup with `deploy/backup/backup.sh` and keep it aside, outside the normal retention
   schedule.
2. Run `cli verify-audit-chain` and read the department's audit log around the voting window.
3. Escalate to the department and the university. The usual outcome is §3.3: cancel and
   re-run the election.

### 3.5 `verify-audit-chain` reports BROKEN

Someone with database access changed or deleted audit entries. The printed entry id is the
first one that no longer matches.

1. Take a backup immediately and keep it.
2. Compare with your latest off-site anchor: run `cli audit-anchor` and compare with the hash
   you recorded.
3. Run `cli verify-results`. If every counted election still re-checks OK, its results are
   intact; the tampering was in the log only.
4. Rotate the database passwords (`MV_DB_OWNER_PASSWORD`, `MV_APP_DB_PASSWORD`) and review who
   has shell access to the server.

### 3.6 Lost phone (two-factor sign-in)

- **An ELCOM account:** the System Admin uses **Reset password** on the department. This also
  turns off the account's two-factor sign-in. The committee sets a new password with the link
  and enrols the new phone from Profile.
- **A System Admin:** another admin, or someone with shell access, verifies the person's
  identity in person, then runs `cli reset-totp --username NAME`. The admin must enrol again at
  their next sign-in. Admin pages stay blocked until they do.
- **A System Admin who also lost their password:** `cli issue-reset-link --username NAME`.

---

## 4. Backups

`deploy/backup/backup.sh` makes an encrypted `pg_dump` and a media archive with
[age](https://age-encryption.org). Run it nightly from cron:

```cron
30 2 * * * cd /srv/mauvote && BACKUP_DIR=/srv/backups AGE_RECIPIENT=age1... ./deploy/backup/backup.sh >> /var/log/mauvote-backup.log 2>&1
```

- Copy `/srv/backups` off-site after each run (for example `rclone sync` to an S3 or B2 bucket).
- Keep the **age private key off the server**: store it in a password manager, plus a printed
  copy in a sealed envelope with the department. Without it, backups cannot be decrypted.
- Also take a backup by hand **just before voting opens** and **right after results are
  published**.
- Retention (D12): backups taken while an election was open are deleted 30 days after its
  results are published. This limits how long anything could be correlated with voting times.

## 5. Restore drill

Before each election season, prove that the latest backup restores and checks out:

```sh
AGE_IDENTITY=/path/to/mauvote-backup.key ./deploy/backup/restore-drill.sh
```

The script:

1. decrypts the newest backup in `/srv/backups` (or the file you pass);
2. restores it into a scratch database `mauvote_restore_drill` next to the live one (the live
   database is not touched);
3. runs `verify-audit-chain`, `verify-results` and `audit-anchor` against the restored copy;
4. drops the scratch database.

It must end with `Restore drill PASSED`. Compare the printed anchor hash with your off-site
record. Write the date and result in the operations log, and remove the private key from the
server afterwards.

For a **real** restore onto a new server: install the stack, copy `.env`, start only
`postgres`, decrypt the dump, run `pg_restore -U mv_owner -d mauvote --clean --if-exists`,
restore the media archive into the `media` volume, then start the other services and follow
§3.1 from step 4.
