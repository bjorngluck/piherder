# PiHerder admin guide

Practical reference for operators and admins: roles, users, security policy, schedules, Docker inventory, feature flags, Jobs page, production deploy, and API tokens.

> **Prefer the user wiki** for day-to-day reading: repo [`wiki/`](../wiki/) built with MkDocs (`pip install -r requirements-docs.txt && mkdocs serve`). This file remains the long-form single-document reference and source material for the wiki.

Related: [ROADMAP_ECOSYSTEM.md](ROADMAP_ECOSYSTEM.md) · [FEATURE_PLAN_IAM_2FA_UPDATES_NOTIFICATIONS.md](FEATURE_PLAN_IAM_2FA_UPDATES_NOTIFICATIONS.md) · [FEATURE_PLAN_SSO_OIDC.md](FEATURE_PLAN_SSO_OIDC.md) · [SSO_AUTHENTIK_TEST.md](SSO_AUTHENTIK_TEST.md) · [FEATURE_PLAN_PWA_PUSH_NOTIFICATIONS.md](FEATURE_PLAN_PWA_PUSH_NOTIFICATIONS.md) · [DECISION_IOS_PUSH.md](DECISION_IOS_PUSH.md) · [DECISION_PLAN_STABILISATION.md](DECISION_PLAN_STABILISATION.md) · [SECURITY.md](../SECURITY.md) · [DEMO_SITE.md](DEMO_SITE.md)

---

## Public demo (`PIHERDER_DEMO_MODE`)

Gated demo at **https://piherder-demo.hacknow.info** (dedicated VPS + Docker Compose + Cloudflare Access). App behaviour: banner, blocked onboard/API tokens, canned jobs, auto-seed. **Maintainer runbook:** [DEMO_SITE.md](DEMO_SITE.md). User-facing blurb: [wiki/operations/demo-site.md](../wiki/operations/demo-site.md). Compose overlay: `docker-compose.demo.yml`. Seed restore is **ops CLI only** (`scripts/demo-maintain.sh` / `demo_seed/reset.sh`) — there is no in-app RESET (shared-account vandalism). Turnstile: `PIHERDER_TURNSTILE_*` on login.

---

## 1. Roles (RBAC)

Three roles, lowest → highest privilege:

| Role | Read fleet UI | Run backups / patch / Docker / schedules | Manage users |
|------|---------------|------------------------------------------|--------------|
| **viewer** | Yes | No (POST/PUT/PATCH/DELETE blocked except self-service) | No |
| **operator** | Yes | Yes | No |
| **admin** | Yes | Yes | Yes (`/auth/users`) |

### Viewer self-service (allowed writes)

Viewers may still:

- Log out
- Edit their account (profile, password, avatar)
- Manage their own 2FA (TOTP / passkeys)
- Link / unlink own SSO identity when OIDC is enabled (v1.2+)
- Complete first-login password change and force-2FA onboarding
- Dismiss / interact with **notifications**
- Manage own **Web Push** subscription and preferences (`/api/push`, Account)
- Manage own **pins / favourites** (`/account/favourites/*`, header ★ menu)

They cannot start jobs, change servers, open the Users page, or change Settings security policy.

### How enforcement works

- All logged-in roles can **GET** most pages (read-only browsing).
- Mutating methods (`POST` / `PUT` / `PATCH` / `DELETE`) are checked in auth middleware.
- User admin routes always require **admin**, including GET.
- Missing or unknown role is treated as **viewer** (fail-closed; same as `normalize_role`).

### Sole admin protection

You cannot demote or delete the **last active admin**. Promote another user first.

---

## 2. User administration

**Where:** avatar menu → **Users** (admin only), or Account → “Manage users & roles”.  
**URL:** `/auth/users`

Each user card shows **last login** (app timezone) and a link to that user’s **Audit trail** (`/audit?user_id=…`). Last login updates on successful password login, **SSO login**, trusted-device skip of 2FA, or completed 2FA challenge.

### Create a user

1. Enter email and role (viewer / operator / admin).
2. Use **Generate** (or set a strong password manually). Strength meter + policy apply.
3. On success, a one-time panel shows login URL, email, temporary password, and copyable invite text — **shown once**.
4. New users have **`must_change_password`** set: they must set their own password before using the fleet.

### Password policy

Enforced on register, account change, admin create/reset, and recover-admin. Defaults (also the seed if Settings is empty):

- At least **10** characters
- At least one **uppercase**, one **lowercase**, one **digit**
- At most **72 UTF-8 bytes** (~72 Latin letters/digits; emoji/symbols count as more)
- Special characters recommended by the strength meter, not hard-required

**Available from v1.3:** change these under **Settings → General → Security policy**. Minimum length cannot go below **8**; maximum cannot exceed **72**. Forms always show the live rules text. Policy changes are audited (`password_policy_changed`).

### Roles and delete

- Change role from the user list (sole-admin rules apply).
- Delete requires explicit confirm; you cannot delete yourself.
- Unknown / empty role → treated as **viewer** (fail-closed).

### Credential recovery (no email required)

Per-user actions on **Users** (production lockout recovery):

| Action | What it does |
|--------|----------------|
| **Reset password** | Temporary password (shown once) + `must_change_password`; revokes all sessions + trusted devices. Leaves 2FA intact. |
| **Clear 2FA** | Wipes TOTP + backup codes; revokes sessions + trusted devices. Password unchanged. Force-2FA policy then re-prompts setup. |
| **Reset access** | Full recovery: temp password + clear 2FA + kill sessions. Cannot target yourself. |
| **Sign out sessions** | Invalidates all browser JWTs (`session_version` bump) + trusted devices only. |

Audit actions: `admin_password_reset`, `admin_2fa_cleared`, `admin_access_reset`, `admin_sessions_revoked`.  
Email **Forgot password** (v1.1+) works when SMTP is configured; links use `PIHERDER_PUBLIC_URL` only. Wiki: [Users](../wiki/account-security/users.md#credential-recovery-admin).

### Sole-admin / host lockout recovery

When **no** admin session works, operators with Docker access run the host CLI inside `web`:

```bash
./scripts/recover-admin.sh list
./scripts/recover-admin.sh reset-access --email you@example.com --generate --yes
# equivalent: docker compose exec -T web python -m app.cli.recover_admin …
```

Same effects as UI recovery (temp password, clear 2FA, session_version, optional delete-user to re-open first Register). Full operator guide: [wiki/troubleshooting/locked-out.md](../wiki/troubleshooting/locked-out.md).

### Open registration (no default admin)

There is **no** built-in `admin@example.com` user. An empty database leaves Register open for the **first** account (role **admin**). After that:

- Login no longer offers self-registration; newcomers are directed to **ask an admin**.
- Direct `/auth/register` explains how to request access.
- Admins create users under **Users → Create user** (one-time invite credentials).
- Optional: set `ALLOW_OPEN_REGISTRATION=true` if you intentionally want public sign-up.

### Settings / instance DR (admin)

Timezone, security policy, **console limits**, fleet defaults, PiHerder self-backup **run/restore/download/delete**, Status, and API tokens require **admin**. Operators use fleet jobs and Account self-service only.

---

## 3. Security policy (password + 2FA)

**Where:** **Settings** (`/herder-backups?tab=general`) → **Security policy**. **Available from v1.3.**

Hosted MCP `prune_volumes` dry-run needs `edit`. `confirm` true also needs `destructive`. `edit` does not include that scope. Agents should dry_run first and get a human OK. Use a token without `destructive`, or without the docker feature, if you don't want a delete.

| Setting | Effect |
|---------|--------|
| **Password rules** | Min/max length (floor 8, ceiling 72), required character classes. Live text on register / account / admin / recover-admin. Audited. |
| **Who must enrol 2FA** | Off · admins · operators+ · everyone. Replaces the old all-or-nothing checkbox. |
| **Grace** | 0–60 days after the policy is turned on (home-lab). 0 = immediate wall. |
| **Trusted device** | Login 2FA skip stays on by default (v1.2). Enrol-wall skip is **off** by default. |
| **Step-up windows** | Minutes for Account actions, secrets view, and console grant. |
| **Allowed factors** | Per surface (login / account / secrets / console) × TOTP / passkey / backup. Console env still wins when set. |
| **IdP MFA satisfies login 2FA** | **Default off.** Fail closed if the `amr` (or configured) claim is missing. Never skips Account / secrets / console step-up. |

Stored in PostgreSQL (`appsetting` singleton) with timezone, fleet check defaults, SSO config, console limits, and self-backup schedule.

Account mutations (SSO unlink, passkey revoke) accept **any enrolled 2FA**. Password is only required when no 2FA is enrolled. Wiki: [2FA](../wiki/account-security/two-factor.md). Lost factors: [locked out](../wiki/troubleshooting/locked-out.md) / `./scripts/recover-admin.sh`.

**Email password recovery (v1.1 G1-lite):** when SMTP is enabled under **Settings → Alerts**, login shows **Forgot password?** — one-hour hashed token email; rate-limited; no open reset without SMTP. Admins can still OOB-reset from **Users**.

### 3a. SSO / OpenID Connect (v1.2 Stream S)

**Where:** **Settings → General → SSO / OpenID Connect**.  
**Wiki:** [SSO / OpenID Connect](../wiki/account-security/sso-oidc.md) · lab: [SSO_AUTHENTIK_TEST.md](SSO_AUTHENTIK_TEST.md) · design: [FEATURE_PLAN_SSO_OIDC.md](FEATURE_PLAN_SSO_OIDC.md).

| Topic | Behaviour |
|-------|-----------|
| Protocol | OIDC authorization code + **PKCE**; confidential client |
| Redirect URI | `{PIHERDER_PUBLIC_URL}/auth/oidc/callback` (shown in Settings) |
| Role map UI | Settings: **Add mapping…** modal (IdP group name + role); not raw JSON |
| Link paths | SSO login auto-link by verified email; **Account → Connected accounts** explicit link |
| JIT | Unknown email → new user, role from group map (default **viewer**), password login off until set |
| Password optional | Linked users may **remove password** (SSO-only); **unlink** requires a password (set in same flow if needed) |
| 2FA | Path-agnostic: enrolled TOTP/passkey still required after SSO; sensitive Account actions re-check 2FA |
| Break-glass | Local password remains unless removed. **Require SSO** hides the password form and **rejects non-admin `POST /auth/login`**. **Admins stay password break-glass**. Keep at least one recoverable admin. Missing IdP `email_verified` is **not** treated as verified. |
| Secret storage | Client secret Fernet-encrypted in `appsetting`; included in herder self-backup |

Audit: `sso_login`, `sso_login_failed`, `sso_link`, `sso_unlink`, `sso_user_provisioned`, `user_role_changed`, `user_role_sync_skipped` (sole-admin demotion refused), `user_password_removed`, `user_password_set`.

### 3b. Console policy (timeouts / concurrency)

**Where:** **Settings** → **Console** (same General tab, after Security). **Available from v1.3.**

Idle timeout, max session, max shells per user / instance, ticket TTL, park hold, bind IP/device, revalidate interval, xterm scrollback, **who may open a privileged console** (`admin` default, or `operator`), and **command audit** (off / commands / commands+truncated output; optional **require on every session**; retention 1–90 days, default 14). Defaults match v1.2 for timeouts. Home-lab ceilings (idle ≤ 8h, max session ≤ 12h, 16/user, 64 global). Env wins when a `PIHERDER_SSH_CONSOLE_*` value is set and non-empty; the field shows as locked. **`PIHERDER_SSH_CONSOLE` stays the compose kill switch** (not a Settings checkbox). Grant window and 2FA factors stay on Security. Privileged **Connect as…** always re-prompts 2FA (the fleet grant is not enough). Command audit default **off**; demo never stores transcripts; viewers cannot read them.

Live apply: idle / max / hold / revalidate on the next WS tick; ticket and bind on the next ticket; concurrency on the next new shell (no eviction). Demo writes 403. Audit: `console_policy_changed`.

Wiki: [web SSH console](../wiki/day-to-day/web-ssh-console.md) · [Settings → Console](../wiki/operations/settings.md#console).

### Pins / favourites & host jump (v1.1)

Per-user navigation shortcuts (not fleet config):

| Surface | Behaviour |
|---------|-----------|
| Header **★** | Menu of pins grouped Host / App / Integrations (`GET /account/favourites.json`) |
| Pin star | Toggle host feature, app page (incl. Hosts/Path map with `#map`), or integration |
| Host jump | Overview/Docker/Backups/Services: name → overview; ▾ → same feature other hosts (Docker/Backups filtered by feature flags) |

Model `UserFavourite` (migrations **033**, **034**). Cap 24. Allowlisted kinds only — no free-form URLs. Wiki: [Pins & host jump](../wiki/day-to-day/navigation-pins.md).

---

## 4. Schedules

Configured per server under **Edit → Schedules** (General / Features / Schedules tabs). Cron uses **5 fields**: `minute hour day month day_of_week` (APScheduler). Check schedules use the app timezone from Settings; same for apply schedules.

**Human-readable schedules (v1.1):** UI shows plain English next to raw cron via shared `cron_human` (backup, OS/container, nmap, self-backup, stale cleanup). Common presets are available where selects exist.

**Feature flags** (Edit → Features) hard-hide dest cards and ⋯ actions on the server screen when off (Backups, OS patch / HA updates, Docker/containers).

**Docker inventory:** compose/container lists are stored as a DB snapshot (`docker_inventory_*` columns) and refreshed in the background (open server/Docker, after mutations, and a fleet job every ~10 minutes for hosts with Docker enabled). The Docker page renders the last snapshot immediately; use **Force refresh** for a full re-collect. **HAOS** hosts do not use compose fleet management (leave Docker feature off).

### Update checks (safe — detect only)

| Schedule | Does | Does not |
|----------|------|----------|
| **OS packages (apt)** | Count ready packages, phased count, reboot-pending | Run upgrade |
| **HAOS** (`os_type=haos`) | Count Core / OS / Supervisor with update available via `ha` CLI | Run `ha … update` |
| **Container images** | Pull/compare image IDs per compose project | `compose up -d` |

Enable checkbox + cron (default suggestion often midnight). Results feed the dashboard, badges, and notifications. Auto-mark may set `os_type=haos` when the SSH fingerprint / `ha` CLI succeeds.

### Patch apply (opt-in — **runs real upgrades**)

Off by default. Requires the matching **feature flag** on the server (OS patch / Docker–containers under **Edit → Features**). On HAOS the same flag is labelled **HA updates** in the UI.

| Option | Behaviour |
|--------|-----------|
| Enable scheduled apply | Registers APScheduler job |
| Only when last check found updates | Skips if last check count is `0` (unknown/`null` still allows run) |
| OS: full-upgrade | **Debian:** uses `full-upgrade` instead of `upgrade` (with update + autoremove). **HAOS:** ignored — apply uses `ha supervisor\|core\|os update` in that order |
| Cron | e.g. weekly Sunday `30 3 * * 0` |

Operator wiki: [HAOS hosts](../wiki/day-to-day/haos-hosts.md) · plan [FEATURE_PLAN_HOME_ASSISTANT.md](FEATURE_PLAN_HOME_ASSISTANT.md).

Also skipped when:

- Feature or apply toggle is off
- A job of the same type is already **pending/running** on that server

Manual UI/API triggers share the same exclusivity: a second `os_patch` / `container_patch` / update-check on a host that already has that type **pending/running** reuses the existing job (HTTP **409** + `already_active` on async/API paths). Those jobs run as `exclusive_job` on the default Celery queue. Raising `CELERY_CONCURRENCY` does not start a second one. See [wiki multi-worker](../wiki/operations/multi-worker.md).

Scheduled apply/audit attribution shows as **system / scheduler** (no user id).

### Bulk actions (Servers list)

**Where:** `/servers` — checkboxes + **Select all visible** (this **page** only). Toolbar appears when something is selected. Row **⋯** menus: open, backup, patch, Docker, settings (feature-gated). List status is **DB-backed** (last update checks / soft embeds) — no live SSH at render.

**v1.3 list chrome:** search box (`q` on name / hostname / IP / DNS / SSH user, plus aliases like `ha` → homeassistant), page size **10 / 20 / 50 / 100** (cookie `ph_per_page`, shared with Jobs / Audit / Docker / discovery), **Pins first** sort. **Reorder** needs All + empty search (`?reorder=1` loads the full fleet). Same pager on Docker stacks and LAN Discovery **list** (map stays unpaged). `GET /api/v1/servers` is capped (`limit` default/max 100, `offset`, optional `q`) and returns `total`.

| Action | Feature flag required on host |
|--------|--------------------------------|
| Check OS / Upgrade OS | OS patch |
| Check containers / Patch containers | Docker / containers |
| Backup | Backups |

`POST /servers/bulk` with `action` + comma-separated `server_ids` (session auth). Ineligible hosts are skipped. Exclusive-job rules still apply per host.

**Docker project lifecycle (v0.6 track):** project ⋯ → **Stop all / Start all / Restart all** → confirm → Jobs `docker_stack_stop` / `_start` / `_restart` with live log (shared exclusive lane with stack deploy). Single-container actions stay on the service row.

**Certificates (v1.1 elevated):** Catalog vault + **deploy targets** (UI rename from service maps): wizard modal, one layout per new target (`pair` \| `combined` \| `pfx`), top Deploy / ⋮ Replace PEM, stage+sudo with server-truth paths, post-deploy **verify** (host fingerprint + optional TLS port probe), Simulate privileges. **Self-managed edge** — Apply to this PiHerder writes `./certs` and reloads Caddy; while mapping is on, NPM renew re-applies; **Remove mapping** opts out without deleting host files. Migrations **032** (`verify_*` on targets). First-cert guide: `/certificates/setup`. Wiki: [Managed certificates](../wiki/integrations/certificates.md).

### Backups

Per-server backup enable + cron on the server/backups UI. Enqueues **Celery** workers (web never runs rsync).

On **v1.8.0**, **Settings → PiHerder backup** also has **Copy the backup drive**: rclone on the herder sends checked paths under `/backups` to a folder in the operator’s Google Drive. The sign-in is a web OAuth client created in their Google Cloud project. A service account is not used. The copy is job `backup_replicate`. It may run for 7 days. Host backups stay on the 2-hour worker limit. It is not the self-backup below, and a failed copy does not change `last_backup_at`. Design: [FEATURE_PLAN_BACKUP_DESTINATIONS.md](FEATURE_PLAN_BACKUP_DESTINATIONS.md). Not in the published **1.7.0** image. It ships in **1.8.0**. On the **v1.9** train the same card can also save **LAN NAS / SMB** (rclone `smb`, one share). Drive and SMB can both be live on **1.9.0**. On `v1.10.0-dev`, **OneDrive** is a third selectable row on the same card. Admin **Remove** (`confirm=remove`) deletes that one provider's row and Fernet secret. The other destination stays. Remote files stay. Demo refuses. Not a job, token route, or MCP tool. A host CIFS mount is not that slice. On **v1.11.0-dev**, a host can opt in to send its own files straight to one or more saved destinations. rclone reads the original files in place. Nothing of that host is written under `/backups` first, and the host does not store a second copy of the tree. The least-privilege script must allow `/var/lib/piherder/rclone`. The finished Backup job and its audit row name the destination. The sign-in stays out. See [PLAN_v1.11.0.md](PLAN_v1.11.0.md).

### PiHerder self-backup

**Settings → PiHerder backup** tab: manual run, schedule, restore. Separate from per-server rsync backups.  
Volume: `./piherder_backups` → `/herder_backups` (writable by container uid **1000**). Image needs **`postgresql-client-16`** for Full DR (`pg_dump` / `pg_restore`).

#### Version matrix (DR honesty)

| Line | “Full” archive | Sole DB disaster recovery? |
|------|----------------|----------------------------|
| **&lt; v1.2.0** (v1.0.x · **v1.1.x**) | JSON row snapshots only — **not** a full Postgres dump | **No** |
| **≥ v1.2.0** | **`pg_dump -Fc` of entire DB** (`database.dump`) + `DATA_ROOT` files · format **v6** · `kind=pg_dump_full` | **Yes** (all tables) |
| Any | **Config only** = light JSON control-plane pack | **No** (by design) |

#### Limitations before v1.2.0 (list in release notes / operator DR)

Archives produced on **v1.0 / v1.1** (and any JSON-only “full” without `database.dump`) had these limits — **still true when restoring those files** on a newer image:

| Limitation | Detail |
|------------|--------|
| **Not `pg_dump`** | Selective JSON of durable tables only |
| **Jobs never backed up** | Job history not in archive; Jobs UI empty after wipe+restore from those files |
| **Audit capped** | “Full” added audit only as a **capped** recent window (~thousands of rows), not unlimited history |
| **Notifications capped** | Recent only |
| **Nmap scan runs excluded** | Inventory/schedules yes; run history / XML no |
| **No rsync trees / external product DBs** | Separate products |

Operator docs: [wiki Self-backup & DR](../wiki/operations/self-backup.md).

#### ≥ v1.2.0 modes

| Mode | Contents | Restore |
|------|----------|---------|
| **Full DR** (default schedule) | Entire Postgres via **`pg_dump -Fc`** + avatars/logos | **`pg_restore`** of `database.dump` + extract `data/` |
| **Config only** | Lightweight JSON control plane | Row upsert (legacy path) |

**Master key:** encrypted fields always need the **same** `PIHERDER_MASTER_KEY`. Restart web/celery after restore so scheduler/VAPID pick up DB state.

---

## 4b. Remove a server from the fleet

**Where:** Server detail → **Edit** → **Remove** tab → **Remove server…**

| What happens | What does **not** |
|--------------|-------------------|
| Server row + stored SSH credentials removed from PiHerder DB | No SSH / remote changes |
| Schedules unregistered; active jobs cancelled | Docker stacks, volumes, media untouched |
| Compose drafts in PiHerder deleted | Host `piherder` user / sudoers / keys left as-is |
| DNS fabric cleanup for host | Backup archives under the backup volume kept |
| Jobs, audit, notifications **`server_id` nulled** (history **kept**) | Age-based DB purge (that is opt-in **Stale data cleanup** below) |

Confirm by typing the **exact server name**.

### Stale data cleanup (Jobs / Audit / nmap runs)

**Where:** Settings → **General** → **Stale data cleanup** (admin).

| Item | Lean |
|------|------|
| Master enable + cron | **Off** until enabled |
| Jobs / Audit | Independently enabled; default **30** days each when on |
| nmap runs + XML under `DATA_ROOT/nmap/` | Separate toggle; default **off** |
| Job type | `stale_data_cleanup` (scheduled or **Run now**) |
| Safety | Never deletes **pending/running** jobs; distinct from per-server backup `retention` |

### LAN Discovery (nmap)

Opt-in Catalog integration — see user wiki [LAN Discovery](../wiki/integrations/lan-discovery.md) and [FEATURE_PLAN_LAN_NMAP.md](FEATURE_PLAN_LAN_NMAP.md).

| Item | Detail |
|------|--------|
| Worker | Profile `nmap`. Not started by a plain `docker compose up`. Image `Dockerfile.nmap`. Queue `nmap`. Concurrency 1. Host network. Root, `NET_RAW`, `NET_ADMIN` |
| Default install | Nmap worker is off until `--profile nmap`. No vuln DB in image layers |
| Vuln pack | Host volume `./piherder_nmap_vuln` (web ro, worker rw); update job on nmap queue |
| Schedules | Multiple; create **and edit**; all off by default |
| Curated options | Timing (`-T3`–`T5`), port scope (top / all / list), UDP, deep **script presets** (none/cpe/offline/full) — no free-form flags |
| Excludes | Always / port-scans / deep-only lists → nmap `--exclude` |
| Kind heuristics | MAC vendor + curated OUI + ports/hostname → advisory badges (`device_classify`) |
| Kind override | `NmapDevice.kind_override` — sticky type when heuristics are wrong |
| Map role | `map_role=gateway` → Hosts map Router spine + **`network_gateway_ip`** app setting; device skipped as outer chip |
| Gateway sticky | Setting gateway role **writes** `network_gateway_ip` if different. **Clearing** the role does **not** clear that IP (spine stays until Network map settings or another gateway). Deliberate. |
| Map names | `NmapDevice.display_name` — operator label for Hosts map chips (survives re-scan) |
| Lifecycle | States new/known/linked/ignored/stale; **Mark known/new** close modal; save map identity auto-knows New; **stale** after 14d without `last_seen` (list path). **Last seen** on list + modal. **Hide** = ignored (off maps). **Purge** = permanent delete (manual only; bulk purge offline from Offline filter). |
| Identity | Prefer MAC key; DHCP IP updates in place; first-MAC upgrade |
| Edit UX | Centered modal from Devices List/Map, Hosts chip (`return=hosts` → map), or server LAN chip (`return=server:{id}` → fleet host); lifecycle actions close modal |
| Devices UI | Single **Devices** tab with **List \| Map** (legacy `?tab=network` → map) |
| Promote | Wizard prefill `?hostname=<ip>&name=` — still manual create |
| Hosts map overlay | Unlinked devices on `/dns/physical` (outer chips; radar; dual layout; **1:1** compact fit); chip opens Network modal with return; lock chip for **nmap ports** progressive expand (compact → ports → Edit) same as fleet hosts |
| Soft embed | Linked device → server list LAN chip + server detail card |
| Discovery ≠ Server | Link / promote / dismiss are operator-driven |
| Worker fence | Compose hard-codes `PIHERDER_NMAP_WORKER=0` (web/main celery) and `=1` (`celery-worker-nmap` + `Dockerfile.nmap`); tasks refuse without nmap binary or when marker is 0 (`worker_guard`). Documented in [`.env.example`](../.env.example) (usually **not** set in `.env` — compose owns it). |
| Agents | Hosted `/mcp` `read_discovery` (scope `read`) and `start_discovery` (scope `jobs`, `confirm` true). The scan uses the saved CIDRs. The agent does not choose ranges. Vulnerability scripts stay off. Adapter **[0.4.4](https://github.com/bjorngluck/piherder-mcp/releases/tag/v0.4.4)** also lists rename, mark, link, purge, `replace_stale_mac`, `fleet_summary`, `list_alerts`, `prune_build_cache`, and `prune_docker`, and sends `confirm=true` on purge. **0.4.3** lists the device tools and `prune_docker` and does not list those four. **0.4.2** does not list `prune_docker`. **0.4.1** omits that query. A linked device cannot be purged. Adapter **0.4.0** lists the scan tools and does not list the device tools |
| Migration | `030_nmap_kind_map_role` — `kind_override`, `map_role` |

### Optional host cleanup (piherder user)

After (or instead of) removing the server from the UI, run the cleanup script **on the target host as root** if you want to drop the least-priv account:

- Edit → **Remove** tab: **Copy script** / **Download .sh**
- Or **SSH access → Host cleanup script** (same script)
- Direct download: `GET /servers/{id}/ssh/cleanup-script`
- Repo: `scripts/cleanup-piherder-user.sh`

```bash
# On the host
sudo bash cleanup-piherder-user.sh                 # sudoers + docker group; keep user
USER_NAME=piherder REMOVE_USER=1 sudo -E bash cleanup-piherder-user.sh
DRY_RUN=1 sudo -E bash cleanup-piherder-user.sh    # preview
```

Does not remove Docker projects or data. Does not remove the server from the PiHerder UI — do that separately if still listed.

---

## 5. Jobs page

**Where:** nav **Jobs** · `/jobs`  
Also: compact **Jobs** panel on each server detail page.

### What is a job?

A row in the job queue for long-running work:

| Type | Typical trigger |
|------|-----------------|
| `backup` | Manual or backup cron → Celery |
| `os_patch` / `container_patch` | Manual or apply schedule → Celery `exclusive_job` |
| `os_update_check` / `container_update_check` / `docker_stack_check` | Manual or check schedule → Celery `exclusive_job` |
| `docker_stack_*` / `template_deploy` / `template_redeploy` / `template_drift_check` | Compose and Catalog actions → Celery `exclusive_job` |
| `host_reboot` | Server **Reboot** or the Home Assistant host card → Celery `exclusive_job`. Refused while OS patch, container patch, or backup is active |
| `retention` | Per-server backup file retention — Celery `housekeeping_job` (no host slot) |
| `stale_data_cleanup` | Opt-in Jobs / Audit / nmap-run purge (Settings → General) → Celery default queue |
| `nmap_discover` / `nmap_inventory` / `nmap_detailed` / `nmap_host_deep` | LAN Discovery scans → **celery-worker-nmap** (`-Q nmap`) |
| `nmap_vuln_db_update` | Vuln pack download on nmap worker |
| `herder_backup` | PiHerder self-backup — Celery `housekeeping_job` (no host; one at a time) |
| `host_facts` | Fleet snapshot — Celery `exclusive_job` (one per host) |

Statuses: `pending` → `running` → `success` / `failed`.

### Fleet Jobs UI

- Filters: server, status, type, date range, per-page
- **Active only** — pending + running
- Click a row → detail modal (summary, log tail, scheduled flag)
- Link to **Audit log** for historical action trail

### Live progress

While a job runs, server UI modals (JobHold / progress) poll job status and log lines. Container/OS patch streams progress into the job details for the holding modal. If the job was already active, JobHold attaches to the existing `job_id` (409 path).

### Exclusive job types (per server)

| Types | Rule |
|-------|------|
| `os_patch`, `container_patch`, `os_update_check`, `container_update_check`, `docker_stack_check`, `template_drift_check` | At most one **pending/running** of that type per server. Celery `exclusive_job`. No backup mutex |
| `docker_stack_deploy` / `_stop` / `_start` / `_restart` / `_down` / `_remove`, `template_deploy`, `template_redeploy` | One active stack mutation per host (shared lane) |
| `host_reboot` | One reboot per host. Also refused while `os_patch`, `container_patch`, or `backup` is pending or running |
| `backup` | Per-host Redis mutex + Celery (separate path) |

### Reports (PiHerder history)

**Where:** header **Reports** (`/reports`) — any signed-in role.  
Aggregates **Job** history, **nmap scan runs**, and **console Audit**: backups, dest size, OS patches, LAN hosts_up, Docker deploys/patches, web-console sessions. Windows 7/30/90 days. Wiki: [reports.md](../wiki/day-to-day/reports.md).

### Jobs vs Audit vs Notifications

| System | Purpose |
|--------|---------|
| **Jobs** | Queue + progress of work units |
| **Audit** | Immutable history of actions (who/what/when, output snippet). Actor is the session user, **API token name + id** (when automation), or system/scheduler |
| **Notifications** | Dismissible inbox (updates pending, failed backup, etc.) |

### Backup audit completion

Backup jobs write lifecycle events (`backup_request` → `backup_queued` → `backup_running` → terminal `backup`). Queued and running rows are phase snapshots (`status=info` on new rows). They are audit noise: **Hide incomplete runs** hides them, and they do not count in the Audit **active** pulse. The **completed** `backup` row includes a compact snippet (per-source sizes, totals) so the Audit feed can show e.g. `2 sources · 1.5 MB` and duration.

### App timezone (display)

**Settings → General → timezone** (IANA name, e.g. `Africa/Johannesburg`) controls how UTC-stored timestamps render in the UI:

| Surface | Behaviour |
|---------|-----------|
| Audit | Event times + duration; header shows active zone |
| Jobs | Finished/started/queued times in app zone |
| Notifications | “Updated …” timestamps |
| Server detail / list | Last backup, last OS/container check, job times |
| Users | Last login |
| Schedules / self-backup cron | Fire times interpreted in app zone |

Storage remains **UTC** (DB `datetime.utcnow()`). Changing the timezone only changes display (and schedule wall-clock), not historical raw values.

### Instance chrome (v1.7 train)

**Settings → General → Instance** (admin). On `v1.7.0-dev` only; the **1.6.0** image has no card.

| Knob | Behaviour |
|------|-----------|
| Instance name | Max 40. Empty keeps the Pi / Herder wordmark. A name is the header, footer, sign-in wordmark, `apple-mobile-web-app-title`, and `/manifest.webmanifest` `name` (short name = first 12 characters). |
| Accent | `--color-accent` and the subtle accent background only. `#00a651` stores as the built-in green. `#e60012` is rejected. Mark PNGs and `theme_color` stay `#e60012`. |
| Show Catalog in the navigation | Default on. Off hides Catalog in the desktop nav and the phone menu. `/catalog` still opens. Same for every account. No env lock. |
| Env locks | Non-blank `PIHERDER_INSTANCE_NAME` / `PIHERDER_ACCENT` lock that field. Demo mode ignores the saved values and both env vars and keeps official chrome. |

Wiki: [Appearance](../wiki/getting-started/appearance.md).

### Exclusive host wait (v1.7 train)

**Settings → General → Jobs.** Minutes 1–1440, stored as seconds, default 1800. `PIHERDER_EXCLUSIVE_HOST_WAIT_SEC` locks the field (30–86400). The worker reads the database on each SSH probe. A Kuma SSH-down binding, an open `host_down` notification, or `last_seen` older than 15 minutes can label a pending exclusive job **waiting on host**. That label does not resume or fail the job. Wiki: [Multi-worker](../wiki/operations/multi-worker.md).

---

## 6. Public hostname, trusted TLS, and PWA / Web Push

Android **installable PWA** and **Web Push** need a **secure context** with a **trusted certificate** and a stable origin. Self-signed Caddy (`tls internal` / `Caddyfile.dev`) is fine for local UI poking; it is **not** reliable for push on phones.

### Hostname and public URL

In `.env` (compose loads these for **web** and **caddy**):

```bash
PIHERDER_HOSTNAME=piherder.example.com
# Include :8443 when using compose host mapping 8443→443
PIHERDER_PUBLIC_URL=https://piherder.example.com:8443
```

- **DNS:** point `PIHERDER_HOSTNAME` at the host (or your outer reverse proxy).
- **Ports (default compose):** HTTP `8888→80`, HTTPS `8443→443`. Open `https://your.host:8443` unless something else terminates 443 for you.

### Volume-mounted TLS (recommended)

1. Place PEM files in the repo’s `certs/` directory (gitignored):

   | File | Role |
   |------|------|
   | `certs/fullchain.pem` | Certificate + chain |
   | `certs/privkey.pem` | Private key |

2. SANs on the cert must include `PIHERDER_HOSTNAME`.
3. Restart Caddy: `docker compose up -d caddy`
4. Browser should show a **trusted** lock for `PIHERDER_PUBLIC_URL`.

See also `certs/README.md`. For local self-signed only, mount `Caddyfile.dev` instead of `Caddyfile`.

### Web Push (VAPID)

**Default (recommended):** on web startup PiHerder **auto-generates** a VAPID key pair once and stores it in Postgres (`pushvapidconfig`). The private key is **Fernet-encrypted** with `PIHERDER_MASTER_KEY`. You do **not** need to run a generate script or set `VAPID_*` env vars for normal use.

Contact claim defaults to `VAPID_CONTACT` if set, else `mailto:admin@<PIHERDER_HOSTNAME>`, else `mailto:piherder@localhost`.

1. Ensure trusted HTTPS + hostname (above) — mobile push needs a secure origin.
2. Start/restart **web** — logs should show `Web Push VAPID ready (source=generated)` (or `source=env` if overriding).
3. **Android:** Chrome → install PWA if prompted → **Account → Push notifications → Enable on this device**.
4. **iPhone / iPad (iOS 16.4+):** Safari → Share → **Add to Home Screen** → open the Home Screen icon → Account → **Enable on this device**. Push does **not** work from a plain Safari tab. See [DECISION_IOS_PUSH.md](DECISION_IOS_PUSH.md).
5. Use **Send test notification** to verify delivery to your devices only (not the whole fleet).
6. Toggle event types (backup failed, OS updates, reboot pending, …) and save.

Push fires only when a **new** open in-app notification is created (not on every fingerprint refresh). Payloads include both classic service-worker fields and **Declarative Web Push** shape for Safari reliability.

**Do not rotate keys casually** — changing the VAPID private key invalidates every device subscription; users must re-enable push.

#### Optional env override

Set `VAPID_PUBLIC_KEY` + `VAPID_PRIVATE_KEY` (+ optional `VAPID_CONTACT`) only if you need to pin keys (e.g. keep the same pair after a DB wipe). Env always wins over the DB row when both public and private are set.

```bash
# Only if you intentionally pin keys — not required for default auto-gen
# VAPID_PUBLIC_KEY=...
# VAPID_PRIVATE_KEY=...   # PEM; use \n escapes or quoted multi-line
# VAPID_CONTACT=mailto:admin@yourdomain.com
```

In-app **Notifications** still work if VAPID generation ever fails; Account will show push as unavailable.

### Prometheus metrics (`GET /metrics`)

Scrape-time gauges (DB only, no SSH). Path is **not** behind login cookies.

| Env | Purpose |
|-----|---------|
| `METRICS_TOKEN` | If set, require `Authorization: Bearer <token>` or `X-Metrics-Token` |
| `METRICS_BACKUP_STALE_HOURS` | Hours without a successful backup before a host counts as stale (default **36**) |

Example Prometheus scrape (internal Docker network is preferred):

```yaml
scrape_configs:
  - job_name: piherder
    metrics_path: /metrics
    static_configs:
      - targets: ["web:8000"]   # compose service name
    authorization:
      type: Bearer
      credentials_file: /etc/prometheus/piherder_token  # or credentials: "..."
```

Useful series: `piherder_up`, `piherder_db_up`, `piherder_servers*`, `piherder_jobs*`, `piherder_notifications_open*`, `piherder_servers_backup_stale`. `piherder_schedule_catchup_total` and `piherder_lock_acquire_failures_total` (`reason` `redis_error` or `busy`) are per process and reset on restart, so sum them across workers and use increase() or rate().

If `METRICS_TOKEN` is empty, treat `/metrics` like `/health` — private network only.

### Multi-file Docker projects

On a server’s **Docker → Full editor…** (or **Edit files**), PiHerder loads primary compose, override, **compose sets** (`docker-compose.<name>.yml`), `.env`, **config/sidecar** files discovered next to compose (e.g. promtail YAML from file binds), and Dockerfile when present. Template desired-state sidecars fill missing host tabs. Tabs edit each file; **Save & Deploy** writes the full set and redeploys. Version history stores multi-file snapshots (merge-on-save so one file no longer wipes the others). Compose on the host still auto-loads override + `.env` in the project directory. Implementers: workspace load is `app/services/compose_editor.py`; pure file-kind helpers in `compose_project_files.py`; host adopt/migrate in `service_templates/host_sync.py`.

**Compose sets:** extra compose files in the **same** project directory appear as under-project pills on the Docker page (All / main / set names). They do **not** create a second project card. Optional **Deploy \<set\> set** runs `docker compose -f <file> up -d` under the same project path. See wiki [Docker overview — Compose sets](../wiki/docker/overview.md#compose-sets-same-folder-one-project-card).

### Docker inventory cache

| Behaviour | Detail |
|-----------|--------|
| Storage | Per-server DB snapshot (`docker_inventory_json`, `docker_inventory_at`, `docker_inventory_status`) |
| Open Docker page | Renders **last snapshot** immediately (no blocking full SSH list) |
| Refresh | Background L1 collect (containers + compose discovery + compose sets, **without** expensive mount `du` on list path) |
| Triggers | Stale on open (server detail + Docker), after Docker mutations, fleet job ~every **10 minutes** (hosts with Docker feature on), **Force refresh** button |
| Stale UI | Banner “Inventory as of …” / “Refreshing…”; last good list kept while refresh runs |
| Feature gate | Inventory refresh only for servers with **Docker / containers** enabled (`container_patch_enabled`) |
| Compose sets | Sibling `docker-compose.<name>.yml` files stored on each project; containers tagged with set key for UI filter |

Mount path full resolve + `du` run on **container expand** (detail row open):
`GET /servers/{id}/docker/container/mounts?name=…` → full Source→Destination paths and per-path host disk usage. Inventory list stays fast; expand restores the previous “full paths + sizes” UX.

### Server screen vs Edit

| Surface | Purpose |
|---------|---------|
| Server detail | Ops: status chips, dest cards (Backups / Docker), host ⋯ actions, Jobs |
| Edit → General | Name, SSH, docker base dir, password |
| Edit → Features | Flags; off = hard-hide related UI |
| Edit → Schedules | OS/container check + apply crons |
| Backups page | Sources, path policy, backup cron, restore |

---

## 7. Production deployment

### Production checklist (v1.2 freeze)

| Item | Action |
|------|--------|
| **Master key** | Unique `PIHERDER_MASTER_KEY` offline + in `.env` — never compose defaults |
| **SECRET_KEY** | Long random JWT signing key — web **refuses to boot** if the value looks like a stock default (`PIHERDER_ALLOW_INSECURE` / `DEMO_MODE` only for labs) |
| **TLS / public URL** | `PIHERDER_PUBLIC_URL=https://…` so session cookies get **Secure** (or `COOKIE_SECURE=true`) |
| **2FA** | Enable for admins (TOTP and/or passkeys); consider **Force 2FA** in Settings; revoke trusted devices if a device is lost |
| **SSO** | Optional OIDC IdP; map groups carefully; keep break-glass local admin; see §3a |
| **CSP (v1.2, nonces v1.6)** | Default on (`PIHERDER_CSP=true`). **Compiled Tailwind** (no Play / no `unsafe-eval`). `connect-src` is `'self'` + public origin / its `wss:` only. Console uses vendored xterm. App pages: `script-src 'nonce-…'` and `script-src-attr 'none'` (Slice 2; no inline handlers). Style stays `'unsafe-inline'`. `/docs` and `/redoc` keep `'unsafe-inline'`. Home enforces. Demo is Report-Only unless `PIHERDER_CSP_ENFORCE=true`. See [SECURITY.md](../SECURITY.md). |
| **Web SSH** | Default off (`PIHERDER_SSH_CONSOLE=false`); operator+ + passkey-preferred 2FA; floating popup + multi-host `/console`. Optional **privileged** identity is console + **Files** (**Connect as…**, extra confirm + fresh 2FA; jobs stay on fleet). Optional **command audit** (Settings → Console; default off; Fernet body; operator+ read). Timeouts, concurrency, ticket/park, bind, scrollback, privileged RBAC, and audit knobs are **Settings → Console** (env still wins if set). Kill switch stays compose-only. **Host mux** (v1.6, Edit → Features, default off): tmux then screen else PTY; Hide detaches; ✕/`bye` kills; never apt-install; HAOS/demo never mux. **Mux-2** (v1.8): SSH access lists and kills leftover `ph-u*` sessions for that host and does not reattach. Remove server still does not `kill-server`. Wiki: [web-ssh-console](../wiki/day-to-day/web-ssh-console.md) · env sample: [console-and-backup.env.example](console-and-backup.env.example) |
| **Host Files** | Default off (`PIHERDER_HOST_FILES=false`). **Files** button on every SSH host (including HAOS). Fleet jail = docker_base or home; privileged jail = `/` minus virtual FS. Operator+ on a real herder; public demo is a **canned** tree (no SFTP). API scope `files` (fleet list/get/put only). UI: edit, zip/unzip, chmod/chown, search (names + contents), preview, `.env` step-up, Docker volumes + `docker cp`. Transfer cap: Settings → Files (default 512 MiB, ceiling 32 GiB; env lock). Wiki: [host-files](../wiki/day-to-day/host-files.md) |
| **Service migrate** | Default on (`PIHERDER_SERVICE_MIGRATE`; set `false` to hide **Move to another host…**). Project **Lock to this host…** is always available (operator+). HAOS is never a migrate source/dest. Flag on: stop → copy → dest up → DNS **or** NPM `forward_host` PUT (proxy-host binding is enough) → TLS/Kuma validate → rebind (maps, Kuma service, Grafana container chips, cert clone). Optional **Adopt into fabric**. Optional leftover `compose down`, or **remove** source project + named volumes (extra ack; dest never wiped). Copy/dest-up fail: JobHold **Start source stack**. A finished Move has no Undo. **v1.5:** job runs on **Celery** (`app.tasks.service_migrate`, same worker as backups). Recycle **web** mid-Move is safe; recycle **celery-worker** fails a running Move (staging kept). Rebuild **web and celery-worker** after migrate code changes. **v1.4** ran on web `BackgroundTasks`. [RELEASE_v1.4.0](RELEASE_v1.4.0.md) is historical. Hosted `/mcp` `start_move` calls that moves route. Undo stays off MCP. `POST /jobs` with `service_migrate` is refused. `POST /api/v1/servers/{id}/moves` with `confirm: true` starts one (leftover stopped). The Home Assistant card (plugin **0.5.3**) uses that route. Wiki: [Move a service](../wiki/docker/service-migration.md) |
| **SSH host keys** | First successful **Test connection** **pins** the remote key (TOFU). Mismatch refuses. Reset the pin under SSH access after a rebuild. New hosts default SSH user **`pi`** (existing rows unchanged). |
| **App port** | Compose binds **`127.0.0.1:8000`** only. A home-network proxy may pass the visitor address. There is no client-IP setting in Compose or `.env`. A public peer is not trusted. |
| **Password-reset URLs** | Built from **`PIHERDER_PUBLIC_URL` only** (Host / `X-Forwarded-Host` ignored). |
| **Backup vanished (B-retry)** | Auto-retry code 24 / vanished 23; soft-OK by default — `PIHERDER_BACKUP_VANISHED_*` |
| **Metrics** | Set `METRICS_TOKEN` if `/metrics` is not private-network-only |
| **Auth chrome** | Unauthenticated `/` redirects to login; version string only when signed in |
| **Roles** | Viewer cannot mutate fleet; Docker **build** stream is operator+ — [wiki roles](../wiki/account-security/roles.md) |
| **Self-backup** | Schedule + offline copy of archives before upgrades |
| **Image pin** | Hub **`1.15.0`** / `1.15` / `latest` (Pin `1.14.0` stays that release. Pin `1.13.0` stays that release. Pin `1.12.1` stays that patch.) |

Published release: [RELEASE_v1.15.0.md](RELEASE_v1.15.0.md). Tag **v1.15.0**. Image `1.15.0` / `1.15` / `latest`. Pin `1.14.0` stays that release. Open train: [PLAN_v1.16.0.md](PLAN_v1.16.0.md) on `v1.16.0-dev`. Package stays **1.15.0**. Not tagged. Published adapter **[0.4.4](https://github.com/bjorngluck/piherder-mcp/releases/tag/v0.4.4)**. The unreleased **0.4.5** line lists `prune_volumes` and is not tagged. Plugin **[0.5.4](https://github.com/bjorngluck/piherder-ha/releases/tag/v0.5.4)** is the current card. Older notes are listed in [docs/README.md](README.md). Security model: [SECURITY.md](../SECURITY.md).

### Environment variables

Full catalog with comments and defaults: **[`.env.example`](../.env.example)** (copy to `.env`). Compose injects those keys into **web** and **celery-worker** (Caddy only needs `PIHERDER_HOSTNAME`). Required: `PIHERDER_MASTER_KEY`, plus a strong `SECRET_KEY` in production.

**LAN nmap fence (compose-owned):** `PIHERDER_NMAP_WORKER=0` on web/main celery, `=1` on `celery-worker-nmap`. The worker is profile `nmap` and does not start with a plain `docker compose up`. It is a second image, root on the host network, with `NET_RAW` and `NET_ADMIN`. Usually **not** set in `.env`. Optional nmap path/image overrides (`PIHERDER_NMAP_VULN_PATH`, `PIHERDER_NMAP_IMAGE`, …) are in `.env.example`. Operator wiki: [env reference, LAN Discovery](../wiki/operations/env-reference.md#lan-discovery-nmap--opt-in).

### Volumes (compose defaults)

| Host path | Container | Purpose |
|-----------|-----------|---------|
| `${PIHERDER_BACKUP_HOST_PATH:-./backups}` | `/backups` | rsync destinations for server backups |
| `./piherder_backups` | `/herder_backups` | PiHerder self-backup archives (chown to uid 1000 if permission errors) |
| `./piherder_data` | `/data` | Avatars, nmap run XML under `nmap/runs/` (Settings live in Postgres) |
| `${PIHERDER_NMAP_VULN_PATH:-./piherder_nmap_vuln}` | `/var/lib/piherder/nmap-vuln` | Vuln pack (web **:ro**, nmap worker **rw**) |
| `./certs` | `/certs` (Caddy, ro) | `fullchain.pem` + `privkey.pem` |

If you previously used `~/backup`, set in `.env`:

```bash
PIHERDER_BACKUP_HOST_PATH=/home/you/backup
```

### TLS & public URL

1. Set `PIHERDER_HOSTNAME` and `PIHERDER_PUBLIC_URL` (include port if not 443).  
2. Place PEMs in `certs/` (see `certs/README.md`).  
3. Prefer Caddy ports **8888/8443** or terminate TLS at Nginx Proxy Manager and reverse-proxy to `web:8000`.  
4. PWA + Web Push need **trusted** HTTPS (not `Caddyfile.dev` self-signed for phones).  
5. With `PIHERDER_PUBLIC_URL` starting with `https://`, auth cookies are set **Secure** automatically (`COOKIE_SECURE` can force on/off).

### Upgrades

```bash
git pull   # or pull published image when available
docker compose up -d --build
# Schema: Alembic runs on web startup (migrations/)
docker compose run --rm --no-deps web pytest -q   # optional smoke
```

Back up `./piherder_backups` and the Postgres volume before major upgrades. Use **Settings → self-backup** for config + encrypted keys.

### Alerts: webhooks & SMTP (v1.1)

**Preferred:** **Settings → Alerts** (`/herder-backups?tab=alerts`, admin) — **alert policy** (per-category severity / mute / debounce / re-alert), webhook URL + event filters (notifications / jobs / backups) + category allowlist, optional secret; SMTP host/port/security + encrypted password, test email, optional alert recipients, **Forgot password** toggle. Host-down uses a Kuma SSH bind (herder does not ping). New nmap devices digest on webhooks. Wiki: [Alerts (email & webhooks)](../wiki/operations/alerts-email-webhooks.md).

**Env fallback** (compose operators; used when Settings webhook URL empty):

```bash
WEBHOOK_URL=https://your-n8n-or-bridge/...
WEBHOOK_NUMBER=+1...
# WEBHOOK_RECIPIENTS=["+1..."]
```

Typical pattern: PiHerder → n8n webhook → Signal CLI. In-app notifications and optional Web Push remain available without webhooks or SMTP.

### Generic links (v1.1 Int-gen)

**Catalog → Integrations → + Link** — bookmark Home Assistant / Frigate / n8n / custom URLs with optional reachability probe and host Services chips. Not a deep vendor API. Wiki: [Generic links](../wiki/integrations/generic-links.md).

### Service templates (v0.4.0)

**Templates** live under top-nav **Catalog** (`/catalog` → Settings-style tabs **Integrations | Certificates | Templates | Network**). They are **your** versioned stack definitions. You **create**, **edit**, and **save** them; deploy is separate.

**Shipped in v0.4.0** (foundation; ops + polish → [PLAN_v0.5.0.md](archive/v0/PLAN_v0.5.0.md)).  
**Docs:** [RELEASE_v0.4.0.md](archive/v0/RELEASE_v0.4.0.md) · [FEATURE_PLAN_TEMPLATES.md](FEATURE_PLAN_TEMPLATES.md) · [PLAN_v0.4.0.md](archive/v0/PLAN_v0.4.0.md) · active [PLAN_v0.5.0.md](archive/v0/PLAN_v0.5.0.md)

#### Create / edit (operator-owned)

1. **Templates → + New template** or **From host…** (pull live compose/.env) or **Edit**  
2. Metadata: slug, name, category, version  
3. Paste or pull **docker-compose.yml**; use `{{VAR}}` in files / `${KEY}` for Compose env  
4. **Variables** as form rows (Add / Remove). Types: `string`, `port`, `password`, `int`, `url`, `email`, **`boolean`**, **`volume`**  
5. Tools on the editor:  
   - **Scan vars + volumes** — detect placeholders / env keys; parameterize hard-coded short mounts and host ports  
   - **Move secrets → .env** — rewrite password-like inline env to `${KEY}` + `.env` placeholders  
6. Checklist rows for post-deploy DNS / first-login notes  
7. **Save** — DB `user` source; operator edits are never overwritten by disk starters  

#### Variable types (non-secret config)

| Type | Deploy UI | Notes |
|------|-----------|--------|
| **boolean** | Yes / No | Writes `true_value` / `false_value` (defaults `true`/`false`) into files |
| **volume** | Storage type + name/path | Modes: **named** Docker volume, **folder in project** (`./…`), **host path** (`/…`). Compose uses `- {{VAR}}` → full short mount `source:target`. Requires `volume_target` (container path) |
| **port** / string / … | Normal fields | Ports validated 1–65535 |

Volume and boolean vars are **never** treated as secrets (no step-up 2FA).

#### Secrets model (home production — locked decision)

| Layer | Behaviour |
|-------|-----------|
| **PiHerder** | Source of truth; secrets Fernet-encrypted; edit/audit/redeploy here |
| **UI reveal** | Cleartext only after **2FA enabled** → **View secrets** → enter TOTP (**step-up**, even if you already used 2FA at login). Unlock cookie ~10 minutes; **Hide secrets** clears it |
| **Host project** | Always write **`.env`** on deploy (empty allowed); `chmod 600` when secrets exist; offline restarts work **without** PiHerder |
| **Docker page** | Template-managed stacks show a **Template** badge; host file editor is gated (prefer deployment page). Intentional host-only edits: **Accept host as desired** on the deployment page |
| **Not default** | Compose `./secrets/` files, Swarm secrets, vault inject — **roadmap** (advanced) |

#### From host

1. Templates → **From host…** → Docker-enabled server + project  
2. Optional: move secret-like values to `.env`  
3. Pull parameterizes **volumes**, **host ports**, **booleans**, and env/secrets into deploy variables; rewrites compose short mounts/ports to `{{VAR}}`  
4. Review in editor → **Save**  
5. Progress overlay while SSH pull runs  

#### Deploy flow

1. **Details** or **Deploy…** → fill variables (incl. volume mode) → pick Docker-enabled host  
2. **Preview** → **Confirm deploy**  
3. **Job** + live log while PiHerder writes files over SSH (compose, **additional files**, always `.env`), locks `.env`, and runs `compose pull` + `up -d`  
4. Desired state **Vn** stored encrypted in PiHerder  
5. **Redeploy** from the deployment page (Job + live log)  

#### Deployment ops (per host+project)

| Action | Effect |
|--------|--------|
| **Check drift** | Job: host files vs desired (compose, `.env`, sidecars) |
| **Accept host as desired** | Copy live host files into desired state; bump Vn; clear drift (this host only) |
| **Import host .env** | Secrets → encrypted SoT |
| **Apply last known config** | Write desired → host + compose (DR / undo host-only edits) |
| **host file editor** (text link) | Multi-file host YAML (may cause drift until Accept or redeploy) |
| **Desired files** | Browse stored compose / `.env` / sidecars on the deployment page |

#### Import zip

Archive with `template.yaml` + `files/`. Still fully editable in the UI after import.

#### Security settings

**Settings → Security policy:**

| Option | Effect |
|--------|--------|
| Require 2FA for all users | Existing force-2FA for the whole UI |
| **Require 2FA for template deploy & secrets** | Operator must have TOTP enabled to confirm deploy or view/edit secrets |

On-host `.env` is cleartext but mode `600` (owner-only). Treat host disk encryption and SSH access as part of home-lab security. Advanced secret stores are future roadmap.

#### Builtin pack refresh

Disk starters under `service_templates/` seed the DB when a slug is **missing**. Rows still marked `source=builtin` are **refreshed** from disk when the checksum changes. After you **Edit + Save**, source becomes `user` and is never auto-overwritten.

#### Self-backup

Herder self-backup includes `service_templates` catalog rows and `stack_deployments` (encrypted secrets travel as ciphertext — same `PIHERDER_MASTER_KEY` on restore).

---

### Uptime Kuma integration

Optional **integration hub** under top-nav **Catalog** (`/catalog` → **Integrations | Certificates | Templates | Network**, ops-hero + full-width tabs). You can **deploy** Kuma via Templates, then connect the integration for status/bindings. **Certificates** vault (Catalog → Certificates): NPM pull or PEM upload, **deploy targets** + wizard, SSH deploy + verify — Docker not required; system paths (e.g. OctoPi `/etc/ssl/snakeoil.pem` + HAProxy) use staging under the SSH user home + `sudo install` post-deploy — see wiki [Managed certificates](../wiki/integrations/certificates.md#cookbook-octopi-haproxy-host-no-docker-least-priv-piherder). **Network maps** (Catalog → Network / Hosts map `/dns/physical#map` / Path map `/dns/logical#map`): host A records, service paths, Pi-hole adopt, LAN/gateway/public IP + optional Kuma on router/WAN; stack panel **published port** chips and cross-host manual edges; mobile list-first with **Show map** / **Hide map** / Full screen (hamburger exits fullscreen) — see wiki [Network maps](../wiki/integrations/dns-fabric.md).

**Design / plan:** [FEATURE_PLAN_INTEGRATIONS.md](FEATURE_PLAN_INTEGRATIONS.md)

#### Connect Kuma

1. In Kuma: **Settings → API Keys** — enable API keys and create a key (copy once).
2. From a host that can reach Kuma (same path as PiHerder **web** and workers):

   ```bash
   curl -sS -u ":$KUMA_API_KEY" "https://uptime.example.com/metrics" | head
   ```

3. PiHerder → **Catalog → Integrations → + Uptime Kuma** — base URL + API key → Save.  
4. **Optional (recommended for deep links on Kuma 1.23):** add Kuma username/password on Edit. Metrics labels often omit numeric monitor ids; login syncs name → `/dashboard/{id}`. You can also type **Dashboard ID** per binding.  
5. Poll interval default **60s** (Settings on the integration); **Test** / **Poll now** available.

Credentials (API key + optional login) are Fernet-encrypted with `PIHERDER_MASTER_KEY` and included in **PiHerder self-backup**.

#### Binding scopes

| Scope | Role | Where you see it |
|-------|------|------------------|
| **SSH** | `ssh_reachability` | Server list chip, server detail, server Services (summary) |
| **Host service** | `service` without Docker project | Server detail “Host services”, **Services** page — e.g. Home Assistant on HAOS |
| **Docker** | `service` + compose project [/ container] | Docker stack chips + **Services** page |

- **Suggest matches** maps unbound servers to TCP/SSH monitors by hostname/IP/port.  
- HTTP monitors expose **TLS valid** + **days remaining** from Kuma Prometheus series.  
- Down transitions open in-app notifications (and optional Web Push: Account → **Integration monitor down**).

#### Services UI

| Path | Purpose |
|------|---------|
| `/integrations` | Connect Kuma, bind SSH + services, inventory |
| `/servers/{id}/services` | Per-host service list: URL, status, TLS, Open service / Open in Kuma, logos |
| `/services` | Fleet icon grid: filter All/Up/Down/TLS issue, search, logos (dashboard **Services** tile) |
| Dashboard | Services count (+ down count) → `/services` |

#### Service logos

- **Auto:** favicon / apple-touch-icon fetch from the monitor’s HTTP URL (on bind and poll if missing).  
- **Manual:** Services page or fleet grid → **Logo…** → Upload / Fetch favicon / Remove.  
- Stored under `DATA_ROOT/service_logos/` (compose volume `./piherder_data` by default).

#### Reboot note

Least-priv sudoers allow **`/usr/sbin/reboot`** (and common paths). PiHerder schedules reboot in the background (`sleep 1` then `sudo -n` on the reboot binary) so SSH returns quickly, closes the client with a short timeout, and clears `reboot_pending` after a successful send. This avoids hangs when the host (especially the PiHerder host itself) dies mid-request.

### Grafana integration

Optional **read-mostly** link into an existing Grafana (**Catalog → Integrations**, same hub as Kuma). PiHerder does **not** deploy Grafana.

**Design:** [FEATURE_PLAN_INTEGRATIONS.md](FEATURE_PLAN_INTEGRATIONS.md)

#### Connect Grafana

1. (Recommended) In Grafana: **Administration → Service accounts** — create a Viewer service account and token (`glsa_…`).
2. From a host that can reach Grafana:

   ```bash
   curl -sS -H "Authorization: Bearer $GRAFANA_TOKEN" "https://grafana.example.com/api/health"
   curl -sS -H "Authorization: Bearer $GRAFANA_TOKEN" "https://grafana.example.com/api/search?type=dash-db" | head
   ```

3. PiHerder → **Catalog → Integrations → + Grafana** — base URL, optional token, and **three template kinds**  
   (all use Grafana’s `var-` prefix):

   | Kind | When used | Default-style template |
   |------|-----------|------------------------|
   | **Host metrics** | Binding kind = Host metrics | `var-job={hostname_short}_exporter` |
   | **Containers (host)** | Containers, no container selected | `var-job={hostname_short}_cadvisor` |
   | **Containers (one)** | Containers + container name | `var-job={hostname_short}_cadvisor&var-container={container}` |
   | **Host logs** | Binding kind = Host logs | `var-host={hostname_short}` |

   `{hostname_short}` = first DNS label (`host-a.example.com` → `host-a`).  
   Edit templates to match **your** Grafana variable names (`job`, `container`, `host`, …).
4. **Poll / Test** stores health and dashboard inventory (with token).
5. **Bind** with a **kind** (tabs on the integration detail page; **Clone** prefill supported):
   - **Host metrics** / **Host logs** → **Grafana** dest card on **server detail**
   - **Containers** host overview (no container) → server detail Grafana card  
   - **Containers** + container → Docker page (see below)
6. **Preferred name** (recommended when many hosts share a dashboard):
   - Set on the integration **Inventory** tab (input per dashboard UID)
   - Stored as `config_json.display_names[dashboard_uid]`
   - Applies to **all existing** binds of that UID and **any new** binds later; survives **Poll**
   - Blank + **Save** clears preferred name → chips follow the Grafana title again
   - Binding tabs: **Clone** / **Remove** only (no per-row rename)

Without a token you can still deep-link by pasting dashboard UIDs; inventory list will be empty. Token is Fernet-encrypted and included in herder self-backup (same `PIHERDER_MASTER_KEY` on restore).

#### Open Grafana from a container (mobile-friendly)

On **Docker** for a host, each bound container shows a **Grafana** chip (not a cryptic abbreviation). Tap opens the dashboard with host + container query vars already applied.

Also available without relying on hover tooltips:

| Surface | Action |
|---------|--------|
| Row chip | Tap **Grafana** → new tab with filter |
| Container **⋯** menu | **Grafana: &lt;dashboard title&gt;** |
| Expand container row | **Open &lt;dashboard&gt; in Grafana →** |

#### Paths

| Path | Purpose |
|------|---------|
| `/integrations/new/grafana` | Add connection |
| `/integrations/{id}` | Health, inventory, tabbed bindings |
| Server detail | Grafana rows → dashboard with host vars |
| Docker stack | Per-container **Grafana** chip / ⋯ / detail link |

Placeholders: `{hostname}`, `{hostname_short}`, `{name}`, `{name_lower}`, `{ip}` / `{ip_address}`, `{server_id}`, `{host}`, `{container}`, `{docker_container}`, `{project}`, `{docker_project}`, `{compose_service}`.  
Grafana variables need the **`var-`** prefix (`var-job=…`, not bare `job=…`).

### Generic links (HA / Frigate / n8n / custom)

Thin **bookmark + reachability** entries (**Catalog → Integrations → + Link**). Not full product adapters.

| Field | Notes |
|-------|--------|
| Product preset | Home Assistant · Frigate · n8n · custom (sets default name + health path) |
| Base URL | Must be reachable from web/workers for Test/Poll |
| Health path | GET probe; 2xx/3xx and 401/403 = reachable |
| Bearer (optional) | Encrypted; only for authenticated probes |
| Host binding | `role=service` chips on server / fleet Services |

Wiki: [Generic links](../wiki/integrations/generic-links.md). Automate PiHerder from n8n/HA with [API tokens](API.md), not this adapter.

### Prometheus / Grafana scrape

```yaml
scrape_configs:
  - job_name: piherder
    metrics_path: /metrics
    static_configs:
      - targets: ["web:8000"]
    authorization:
      type: Bearer
      credentials: "<METRICS_TOKEN>"
```

Set `METRICS_TOKEN` whenever `/metrics` is not on a fully private network. Series include `piherder_up`, `piherder_servers*`, `piherder_jobs*`, `piherder_notifications_open*`, `piherder_servers_backup_stale`.

### Image publish (when ready)

Multi-arch image on Docker Hub: **`bjorngluck/piherder`** (`1.10.0` / `1.10` / `latest`, linux/amd64 + linux/arm64). Official compose pulls the image — `docker compose up -d`. See [PUBLISH_IMAGE.md](PUBLISH_IMAGE.md). Current git release: **v1.10.0** — [RELEASE_v1.10.0.md](RELEASE_v1.10.0.md). Pin `1.9.0` / `1.9` stays the previous image. Hosted MCP is `POST /mcp` on **web**. stdio `uvx` is the air-gapped fallback, not a second Compose service.

**Supported deploy path:** Docker Compose (this repo). Platform reliability (host dependency checks, Settings → **Status**, multi-worker Celery) is live — see [ROADMAP_ECOSYSTEM.md](ROADMAP_ECOSYSTEM.md) § Horizon 0.5. Kubernetes and bare/local install are under consideration only, not supported install paths today.

### Multi-worker Celery (backups, Move, exclusive jobs)

Backups can run **in parallel across different hosts**. The same host never has two active backups at once (Redis mutex `piherder:server_lock:backup:{server_id}`). **Move** (`service_migrate`) takes that same mutex on **both** source and dest (lower id first) so a backup cannot overlap a copy. Recycle **web** does not fail a running Move; recycle **celery-worker** does.

| Concept | Meaning |
|---------|---------|
| **Node** | One Celery worker process/container (what `inspect().ping()` lists) |
| **Pool slots** | Prefork children inside a node (`CELERY_CONCURRENCY`) — each can run a backup |

**Default:** `1 node · 2 pool slots`. Those two slots already run independently. A second *node* is optional (HA during restarts, or more machines) — not required for two parallel backups on one host. Prefer raising `CELERY_CONCURRENCY` before scaling containers.

| Knob | Default | Notes |
|------|---------|--------|
| `CELERY_CONCURRENCY` | `2` | Pool slots in the `celery-worker` container. Raise for larger fleets (CPU/RAM + SSH budget). |
| `PIHERDER_SERVER_LOCK_TTL` | `7200` | Redis mutex TTL (seconds) if a worker dies mid-rsync. |
| Shared volumes | required | `web` and `celery-worker` must mount the same `/backups` (and usually `/data`, `/herder_backups`). |
| Cancel | unchanged | Jobs UI / API revoke via `Job.celery_task_id`; worker releases the mutex in `finally`. |
| Worker death | lock TTL + stale job cleanup | Abandoned DB rows are marked failed after the stale threshold. |

Optional multi-container scale: remove `container_name` from `celery-worker` and run `docker compose up -d --scale celery-worker=N` (same image, volumes, Redis). Status will show **N nodes** and sum of pool slots.

Redis visibility for an unacked task is **3 hours**, above the 2-hour hard limit, so a still-running host backup is not started twice. **Drive copy** acks when received and may run for **7 days**. **`host_bootstrap`** uses `host_bootstrap_job` on this same queue. That task acks on receipt, so the global late ack and the visibility window do not redeliver it. The message expires after 120 seconds if no worker takes it. It is not retried. The result backend does not store its arguments. Celery then discards the message without running it. The pending job is failed (`expired before a worker picked it up, rerun with a fresh password`), which frees that host for another bootstrap. If another `host_bootstrap` already holds that host, the new row fails at once (`another job holds this host, rerun when it finishes`) and the password is not queued. The same sweep runs if the revoke signal is missed: a pending `host_bootstrap` older than 120 seconds plus a short grace is failed for the same reason.

**Celery default queue:** `backup`, `backup_replicate`, `service_migrate`, `service_migrate_undo`, `service_migrate_dest_recover`, stale cleanup, `housekeeping_job` (`retention`, `herder_backup`), `exclusive_job` (OS/container patch, update checks, stack lifecycle, templates, `host_reboot`, `host_facts`), and `host_bootstrap_job` (`host_bootstrap`, ack on receipt, no retry, expires after 120 seconds). **nmap queue:** LAN scans and the vuln pack, on `celery-worker-nmap` only. Exclusive DB rules still prevent two concurrent jobs of the same type on one host. `retention` and `herder_backup` do not take that host slot. Raising `CELERY_CONCURRENCY` does not double-run a container patch. Recycling **web** does not fail a Celery job. Recycling **celery-worker** fails one that is **running**. Wiki: [Multi-worker](../wiki/operations/multi-worker.md).

### Optional scheduler service

Web runs the schedule in-process unless you move it. Hosted `/mcp` stays in web. A second web replica is not required.

Set `PIHERDER_SCHEDULER_EXTERNAL=true`, recreate **web**, then `docker compose --profile scheduler up -d scheduler`. The scheduler process holds a Redis lock (`piherder:scheduler:leader`) and web pauses its schedule. If that process stops, the lock expires and web takes the schedule again. Leave the flag unset and the profile off to keep the schedule in web. About reads the scheduler process job list while the flag is on.

Full env list: [`.env.example`](../.env.example).

### Host dependency check

**Where:** Server detail shows a **read-only** snapshot. Re-check under **SSH access → Check dependencies** (also runs after successful **Test connection**, key deploy, and least-priv provision).

Probes tools needed for **enabled** features only (`rsync` / sudo path when Backups are on, `docker` when Docker is on, `apt` on Debian, or **`ha` CLI** on HAOS). Stores a snapshot on the server row. The check does not install packages. On `v1.13.0-dev`, **Bootstrap missing tools** (`POST /servers/{id}/host-deps/bootstrap`, operator, refused in demo) queues exclusive Celery job `host_bootstrap` and can install missing `rsync` or official Docker CE for Ubuntu, Debian, and Raspbian. Optional bootstrap SSH username covers a host already on restricted `piherder`. The one-time sudo password is Fernet-encrypted in the broker only until a worker picks it up, acked on receipt, expires after 120 seconds, is never retried or redelivered, and is never logged. A worker crash marks the job failed and the operator reruns with a fresh password. If no worker takes the message, the pending job fails with `expired before a worker picked it up, rerun with a fresh password`. A second bootstrap while one already holds the host fails at once with `another job holds this host, rerun when it finishes`, and the password is not queued. It is not written to the job row or the audit row. Progress and errors stay in the SSH access window. Audit action `host_bootstrap`. It is not on `/api/v1` or `/mcp`. Package stays **1.12.1**. Wiki: [Add a server](../wiki/day-to-day/add-server.md).

### Stack Status

**Where:** Settings → **Status** (admin). Manual **Check now** plus a 2-minute scheduled poll. Covers web, PostgreSQL, Redis, Celery, APScheduler, and **mount free space** (fast; deduped when volumes share a disk). **Backup folder breakdown** (full `du` + top-level host sizes) is **on demand** via **View details** so large secondary disks do not slow every check. Celery shows **nodes** (containers) and **pool slots** (`CELERY_CONCURRENCY` — e.g. 1 node · 2 slots). Unhealthy components open in-app notifications (and webhook/push if configured); recovery resolves them. A web shutdown does not mail “APScheduler not running” after the scheduler has already stopped.

---

## 8. Automation API tokens (`/api/v1`)

**Full reference:** [API.md](API.md) · interactive **OpenAPI** at `/docs` (tag **api-v1**).

**Where:** **Settings** → tab **API management** (`/herder-backups?tab=api`). Sub-panels: **Tokens** · **API reference** (in-app `docs/API.md`) · **Endpoint catalog**. **Admin only.**  
**Also:** `GET/POST /api/v1/tokens`, `DELETE /api/v1/tokens/{id}` with admin **session** (not Bearer).

| Model | Detail |
|-------|--------|
| Ownership | **Instance-wide**, admin-managed (not per-user PATs) |
| Secret | `ph_…` shown **once** at create or **rotate**; **Copy token** + **Test now** + one-time **MCP client config** snippet in UI; stored hashed |
| MCP agent preset | Create form checkbox: suggests `mcp-…` name, default scope `read`; add `jobs` / `edit` / `files` as needed. One-time snippet is hosted `POST /mcp` plus Bearer. `uvx` is the collapsed air-gapped fallback |
| Expiry | Optional never / 30d / 90d / custom (`expires_at`); expired tokens fail lookup |
| Test now | After create/rotate: verifies secret, scopes, and whether *your browser IP* passes the allowlist (admin session; no `read` scope required) |
| Capability scopes | `read` · `jobs` · `edit` · `files` · `admin`, editable later without rotating. `admin` is off unless ticked. MCP sign-in cannot grant it |
| Feature allowlist | Optional `feature:backup` · `feature:os` · `feature:docker` (none = all features) |
| IP allowlist | Optional IPs/CIDRs per token; empty = any IP (use empty for roaming MCP laptops); enforced on backend using Caddy-forwarded client IP |
| Rotate | New secret, same name/scopes/IPs/expiry; old secret stops immediately |
| Revoke | Soft-disables secret; **row is kept** (name, id, scopes) for audit trail — never hard-deleted in UI |
| List filter | **Active** (default) · **Revoked** · **All** — counts on each pill |
| Last used | Updated on each successful Bearer request; shown in Settings |
| Audit trail | Link per token → `/audit?api_token_id=…` (actor shows token **name** + **id**; works after revoke). Mutations (jobs, feature flags, host-file writes, and host-file list/download) record that actor. Ordinary read GETs (health, summary, servers, inventory, jobs) do not |
| Server flags | Jobs still require the server’s feature enabled (toggle via UI or `PATCH …/features`) |

| Scope | Allows |
|-------|--------|
| `read` | Catalog `GET /api/v1`, health, servers, jobs |
| `jobs` | `POST /api/v1/servers/{id}/jobs` |
| `edit` | `PATCH /api/v1/servers/{id}/features` |
| `admin` | GET `/api/v1/admin/users`, `/tokens`, and `/audit`. No password hash, TOTP secret, token secret, hash, or prefix. These GETs write an `api_read` row when read audit is on, at most one per token and path every 5 minutes |
| `feature:*` | Restrict which features jobs/edits may touch |

**CORS:** Off by default. Server-side n8n/HA/curl do not need it. Only set `CORS_ORIGINS` for browser apps on other origins (exact origins; never `*`). See [API.md](API.md).

**Client IP check:** Call via Caddy (8888/8443). `GET /api/v1/health` returns `client_ip` for debugging allowlists.

**Audit client IP (must-have for v0.5.0):** Every request-driven **Audit** row stores `client_ip`.

| Source | Resolution |
|--------|------------|
| Behind Caddy | `X-Forwarded-For` (first hop) → `X-Real-IP` → peer (Caddy **overwrites** headers with `{remote_host}`) |
| Jobs / Celery | IP from job.details at **queue** time |
| Scheduler | Often empty (no HTTP request) |

Also covered: login / login-failed / 2FA, API token lifecycle. UI list + detail show **IP**; search matches IP. Schema: migration **`018_audit_client_ip`**. Middleware + `make_audit_log()` ensure writers do not skip the field. Prefer Caddy ports in production so IPs match real clients (direct `:8000` records the TCP peer only).

### Examples

```bash
# Catalog (scopes + endpoints)
curl -sS -H "Authorization: Bearer ph_…" \
  https://piherder.example.com/api/v1

# Health + resolved client IP (for allowlist debugging)
curl -sS -H "Authorization: Bearer ph_…" \
  https://piherder.example.com/api/v1/health

# List fleet
curl -sS -H "Authorization: Bearer ph_…" \
  https://piherder.example.com/api/v1/servers

# Enable backups feature then run backup
curl -sS -X PATCH -H "Authorization: Bearer ph_…" \
  -H "Content-Type: application/json" \
  -d '{"backup": true}' \
  https://piherder.example.com/api/v1/servers/1/features

curl -sS -X POST -H "Authorization: Bearer ph_…" \
  -H "Content-Type: application/json" \
  -d '{"job_type":"backup"}' \
  https://piherder.example.com/api/v1/servers/1/jobs
```

Prefer least privilege: e.g. n8n backup token = `read` + `jobs` + `feature:backup` + n8n host IP.

---

## 9. Quick admin checklist

1. Create operators/viewers from **Users**; share one-time invite.
2. Optionally enable **Force 2FA** under Settings → General; optionally configure **SSO** (§3a) after `PIHERDER_PUBLIC_URL` is correct.
3. Per server: **Edit → Features** → enable what you need → **Edit → Schedules** for checks → only then consider apply schedules.
4. Prefer “only if updates” on apply schedules; start with a quiet weekly window.
5. Use **Jobs** + **Audit** when diagnosing stuck or failed work; use Docker **Force refresh** if inventory looks stale after host-side changes.
6. For mobile: set hostname + mount trusted TLS certs; optionally configure VAPID for push.
7. For automation: create an API token with least scopes + IP allowlist; rotate if leaked; set `METRICS_TOKEN` if scraping Prometheus.
8. DR: Postgres volume + Settings → PiHerder backup; keep `PIHERDER_MASTER_KEY` safe for encrypted-field restore.

---

## 10. Implementation pointers (for developers)

| Concern | Location |
|---------|----------|
| Roles / middleware | `app/security/auth.py` |
| Password policy | `app/services/password_policy.py` |
| User admin routes | `app/routers/auth.py` (`/auth/users`) |
| Settings UI (tabs) | `app/routers/settings.py`, `app/templates/herder_backups.html` |
| Operational settings (DB) | `app/services/app_settings.py`, model `AppSetting` |
| Shared confirm modal | `app/templates/base.html` (`PiHerderConfirm`, `data-confirm`) |
| Scheduler registration | `app/services/scheduler.py` |
| Job create / progress | `app/services/jobs.py` |
| Fleet Jobs page | `app/routers/jobs_page.py`, `app/templates/jobs.html` |
| Web Push service / APIs | `app/services/push.py`, `app/routers/push.py` |
| Prometheus `/metrics` | `app/services/metrics.py`, `app/routers/metrics.py` |
| Token REST API | `app/routers/api_v1.py`, `app/services/api_tokens.py`, model `ApiToken` |
| CORS (opt-in) | `app/services/cors_policy.py`, env `CORS_ORIGINS` |
| Docker multi-file versions | `app/services/docker_versions.py`, compose edit UI |
| Docker inventory cache | `app/services/docker_inventory.py`, stack fragment in `server_docker.py` |
| PWA assets | `app/static/manifest.webmanifest`, `app/static/sw.js`, `/sw.js` |
| Unit tests | `tests/test_rbac.py`, `test_api_tokens.py`, `test_app_settings.py`, `test_cors_policy.py`, `test_herder_backup.py`, … |
| Herder self-backup | `app/services/herder_backup.py` |
| Ecosystem roadmap | `docs/ROADMAP_ECOSYSTEM.md` |
| Host lifecycle plan (H2.75) | `docs/FEATURE_PLAN_HOST_LIFECYCLE.md`. Docker bulk (**0.6**); wizard onboard (**0.7**); LAN Discovery (**0.8**, `docs/archive/v0/RELEASE_v0.8.0.md`); host stats/commands and bootstrap/DNS, web SSH later (`docs/archive/v0/PLAN_v0.9.0.md`) |
