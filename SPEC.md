# PiHerder Specification & Roadmap

![PiHerder Logo](app/static/images/piherder-logo.png)

> **Repository:** [github.com/bjorngluck/piherder](https://github.com/bjorngluck/piherder)  
> **Status:** Historical phase checklist (v1.0 era). **Current package:** [v1.12.1](docs/RELEASE_v1.12.1.md) · [PLAN](docs/PLAN_v1.12.0.md). Package **1.12.1**. Image `1.12.1` / `1.12` / `latest`. Pin `1.12.0` stays that patch. Pin `1.11.1` / `1.11` is the previous minor image. Released 2026-10-23. Prior: [v1.12.0](docs/RELEASE_v1.12.0.md) · [v1.11.0](docs/RELEASE_v1.11.0.md) · [v1.10.0](docs/RELEASE_v1.10.0.md) · [v1.9.0](docs/RELEASE_v1.9.0.md) · [v1.8.1](docs/RELEASE_v1.8.1.md) · [v1.7.0](docs/RELEASE_v1.7.0.md).  
> **Last updated:** 2026-10-02 — do not treat this file as the operator guide (use the wiki + RELEASE).

This document is the canonical spec for PiHerder. Use it to track work in a [GitHub Project](https://docs.github.com/en/issues/planning-and-tracking-with-projects/learning-about-projects/about-projects) — each unchecked item below maps cleanly to an issue or project card.

**Operator docs:** **[https://piherder-docs.hacknow.info/](https://piherder-docs.hacknow.info/)** (live wiki) · source [wiki/](wiki/) · [docs/ADMIN.md](docs/ADMIN.md) (long-form) · [docs/ROADMAP_ECOSYSTEM.md](docs/ROADMAP_ECOSYSTEM.md)

---

## Decisions Log (Grok collaboration — July 2026)

### Settings & Configuration Strategy
- **Database-first**: User prefs, per-server config, **and** instance operational settings (timezone, force 2FA, fleet defaults, self-backup schedule) → PostgreSQL (`appsetting` singleton + domain tables). Travels with DB dumps and PiHerder self-backup.
- **Files**: avatars / binary blobs under `DATA_ROOT` only; legacy `herder-config.json` is imported once into DB if present.
- **Sensitive runtime** (`PIHERDER_MASTER_KEY`, DB creds) → `.env` + Docker secrets (never in Settings UI / DB rows as plaintext deploy secrets).
- Rationale (2026-07-10): DR and persistence — one restore path for “how the instance was configured,” not a split brain between volume files and Postgres.

### UI Theming
- Base: Light + Dark themes using Raspberry Pi branding (red `#E60012`/`#C8102E`, green `#00A651`).
- Default to system preference, with manual toggle.
- Stylesheets: `themes.css` (tokens + chrome) + `fabric.css` (Network mesh) + `fabric-stack.css` + `dns-hub.css` + `ops.css` / `ops-auth.css` / `ops-pages.css` (`ph-dense-*` lists, ops-hero + auth) — query-busted; SW network-first for CSS/JS.
- Ops UI: shared **ops-hero** dual-line pulse on Servers, Jobs, Audit, Alerts, Catalog, Settings, Account, Users, fleet Services, host Docker/Backups (`app/services/ops_pulse.py` + page-local pulses).
- **One list markup per surface** — dense rows reflow with CSS; no dual mobile-table + desktop-table DOM for the same data.
- **Hero layout contract:** desktop (≥768px) title left · viz right; mobile compact viz under title; **full content width** (no narrow page clamp on Account). Catalog always renders a viz shell so tabs share chrome.
- **Mobile orientation:** portrait↔landscape reflow (viewport vars, close slide-out, Network `PiHerderFabric.refreshLayout` resets map zoom/sizes).
- Auth pages: mesh animation; closed self-registration points operators to admin invite (`ALLOW_OPEN_REGISTRATION` opt-in).
- Goal: Consistent branding, mobile-friendly, delightful UX.
- A standalone test page is available at `/static/theme-test.html` for safe visual validation of the colour scheme without affecting the main application.

### Ecosystem strategy (2026-07-10)
- **Integrations are optional** — core fleet ops (SSH, backups, patch, Docker) work without external products.
- **PiHerder owns fleet truth**; Uptime Kuma / Grafana / NPM / HA enrich or provision via adapters and deep links.
- Prefer **n8n + token REST** over embedding every vendor API in-process.
- **Provisioning** always preview → confirm → audit (same philosophy as opt-in patch apply).
- **AI** is optional, OpenAI-compatible BYO (local or cloud), off by default; Frigate vision stays on Frigate/AI Hat.
- Full multi-horizon plan: [docs/ROADMAP_ECOSYSTEM.md](docs/ROADMAP_ECOSYSTEM.md).

### Integration hub — Uptime Kuma + Grafana (shipped; v0.3.0)
- **Registry** + **Catalog** nav (`/catalog` → Integrations | Certificates | Templates | Network); credentials Fernet-encrypted; herder backup includes rows.
- **Kuma:** API key + `GET /metrics`; optional login for `/dashboard/{id}` deep links (Kuma 1.23 often omits `monitor_id` in metrics).
- **Bindings:** SSH per server; **host services** (no Docker); **Docker project/container**; TLS days from metrics.
- **UI:** server Services page, fleet `/services` icon grid, dashboard Services tile, logos (favicon + upload); server detail dest cards for Grafana + Kuma SSH next to Backups/Docker/Services/Host status.
- **Grafana (v0.3.0+):** service account token; `/api/health` + dashboard inventory; bindings with kinds **metrics / containers / logs**; query templates (`var-` + `{hostname_short}`, `{container}`, …); **preferred name** per dashboard UID on Inventory tab (`config_json.display_names`; current + future binds; survives poll); binding rows **Clone** / **Remove**; Docker **Grafana** chip + ⋯ menu + expanded-row links (touch-friendly).
- **Plan:** [docs/FEATURE_PLAN_INTEGRATIONS.md](docs/FEATURE_PLAN_INTEGRATIONS.md) · **Release:** [docs/RELEASE_v0.3.0.md](docs/archive/v0/RELEASE_v0.3.0.md).

### Platform reliability & deployment (2026-07-10)
- **Remote host dependency check** (done): after SSH / least-priv onboard (and **Test connection**), probe tools for **enabled** features (`rsync`, sudo/plain rsync, `docker`, `apt`); read-only chips on server detail; re-check under SSH access. The check does not install packages. On `v1.13.0-dev`, operators can run **Bootstrap missing tools** separately (`POST /servers/{id}/host-deps/bootstrap`, exclusive Celery job `host_bootstrap`, optional admin `bootstrap_username`, progress stays in the SSH access window).
- **Settings → Status tab** (done): scheduled health (web, PostgreSQL, Redis, Celery nodes/pool slots, scheduler, **mount free**); backup tree breakdown **on demand**; alert on state change only.
- **Multi-worker** (done): `CELERY_CONCURRENCY` (default 2 pool slots in one node) + Redis **per-server backup mutex**; parallel across hosts; prefer concurrency over multi-node unless HA; cancel + stale recovery still correct. **v1.5:** `service_migrate` on the same worker; dual-host backup mutex (lower id first); web recycle does not fail a running Move.
- **Deployment:** **Docker Compose is the supported architecture**. Kubernetes and local/bare install are **under consideration only** — no committed Helm charts or dual-path installers in H0–H2.
- Detail: [docs/ROADMAP_ECOSYSTEM.md](docs/ROADMAP_ECOSYSTEM.md) § Horizon 0.5 and § Deployment architecture.

## Vision

PiHerder is a self-hosted fleet manager for Raspberry Pi (and other Linux) clusters. It replaces brittle cron + bash scripts with an auditable web UI while keeping SSH keys encrypted at rest and never storing plaintext secrets.

**Design principles**

- Replicate battle-tested shell-script behaviour exactly (backups, container patching, OS patching).
- Work offline / air-gapped once built (vendored frontend assets, no runtime CDN deps).
- Every privileged action is audited with user, server, status, and output snippet.
- Secrets decrypted only in memory for the duration of a job.

---

## Phase 1 — Core fleet management (v0.1) ✅

| Area | Status | Notes |
|------|--------|-------|
| SSH keypair generation & upload | ✅ | Fernet-encrypted at rest |
| Server CRUD + manual ordering | ✅ | |
| Per-server feature toggles | ✅ | Backups, OS patch, Docker/containers; hard-hide UI when off (Edit → Features) |
| rsync backups over SSH | ✅ | Multi-source paths, dest overrides |
| Backup retention / cleanup | ✅ | |
| Per-server backup schedules | ✅ | APScheduler cron |
| Container patching | ✅ | `compose pull` + conditional `up -d` |
| OS patching (apt sequence) | ✅ | Live log modal, upgrade XOR full-upgrade, phased-update awareness, reboot-required |
| Diagnostics | ✅ | ping, DNS, system info |
| Audit log + filtering | ✅ | |
| PiHerder self-backup & restore | ✅ | **v1.2 Full** = `pg_dump -Fc` entire DB + `DATA_ROOT`. Pre-1.2 “full” was JSON snapshots (jobs excluded, audit capped) |
| HTTPS via Caddy | ✅ | Ports 8888/8443; trusted PEMs in `./certs` + `PIHERDER_HOSTNAME` (or `Caddyfile.dev` self-signed) |
| PWA + Web Push (Android + iOS Home Screen) | ✅ | Manifest/SW; VAPID auto; Account prefs; iOS decision — [feature plan](docs/FEATURE_PLAN_PWA_PUSH_NOTIFICATIONS.md) · [DECISION_IOS_PUSH.md](docs/DECISION_IOS_PUSH.md) |
| Pi-hole admin link | ✅ | Configurable `PIHOLE_URL` |
| Offline-ready frontend | ✅ | Compiled Tailwind + vendored HTMX / Alpine (no Play CDN) |
| Docker Compose project browser | ✅ | List, redeploy, build, logs; multi-file editor; **compose sets** (sub-views under one project) |
| Docker inventory cache | ✅ | DB snapshot + background L1 refresh; Force refresh for full re-collect; compose set discovery |
| Compose file editing + versioning | ✅ | Drafts, deploy, rollback; multi-file merge-on-save; set files as tabs |
| Runtime topology annotations | ✅ | Category/tags/view groups on stack panel + map expand (presentation only) |
| New Docker project wizard | ✅ | |
| User auth (register / login) | ✅ | Single-user v1 |

### Recent Phase 1 refinements
- Backup success/failure is now determined by per-source `rc == 0` (and absence of errors). Failed runs set status="failed", populate error details in audit, and do **not** update `last_backup_at`.
- **Backup terminal audit (0.5.0):** Celery success path refreshes the Job after `_update_job_status` (fixes stale Session skipping `backup` complete rows). Compact snippet stores source count + sizes for Audit summary lines; duration uses job wall-clock.
- **App timezone display (0.5.0):** Settings IANA zone (e.g. `Africa/Johannesburg`) formats Audit, Jobs, Notifications, and fleet timestamps; ISO strings treated as UTC; client `data-utc` appends `Z` for naive values.
- **Audit client IP (0.5.0):** `AuditLog.client_ip` on every request-driven event (Caddy XFF / X-Real-IP / peer); job queue snapshots IP for Celery finish; login and API-token lifecycle audited; UI list/detail + search.
- rsync always uses `--rsync-path "sudo -n rsync"` (or local sudo) except for explicit root users / HAOS installs, where plain `rsync` is auto-probed and retried.
- PiHerder self-backup scheduling is fully wired (enable, cron, mode=config_only|full, keep, timezone) with UI at `/herder-backups`, APScheduler registration on startup, manual trigger, preview restore, and audit entries.
- Internal refactor for maintainability completed: god modules split (servers.py, backup.py into progress+profiles, docker_management.py → +docker_versions.py, main.py scheduler slim, new focused routers server_docker.py + server_backups.py + audit.py + scheduler.py). All via small modules + re-exports; behavior, routes, and lightweight principle preserved. Largest files now ~500-700 LOC.
- **OS patch apply (manual):** servers list + detail offer update / **upgrade XOR full-upgrade** / autoremove (sudo apt). Holding modal streams apt output (tail-focused); job rechecks upgradable counts before marking done and force-reloads the page. Ubuntu **phased** packages are counted separately in checks/alerts (listed vs actually installable). Audit rows store step results, short summary, post-check counts, and an **apt log tail** (not just “Job #N started”).

---

## Phase 2 — Scheduling, API & polish

### Server onboarding (SSH access)

Server detail **SSH access** panel (not a separate multi-page wizard): deploy key, rotate, test, least-priv user, plus copy-paste scripts. Add-server supports generate/upload key with optional one-time password for deploy.

- [x] **SSH key authentication bootstrap**
  - Deploy via password session or existing key; install public key into `authorized_keys`; verify key-only login; copy-paste install script; audit `server_ssh_key_deployed`; optional clear password after deploy (`SSH access` on server detail).

- [x] **Dedicated least-privilege backup user** *(phase 1: Debian / Pi OS / Ubuntu)*
  - Optional: create e.g. `piherder` with key-only login, optional `docker` group, sudoers for rsync/test and optional apt/reboot; `visudo -cf` before install; copy-paste script always; **Run on host** re-points `ssh_username` after verify. HAOS/specialised systems: instructions only (not automated).

- [x] **SSH key rotation**
  - Per-server: generate new keypair, deploy, verify, swap encrypted private key in DB, remove old public key; leave DB unchanged if verify fails; audit `server_ssh_key_rotated`.

Related backup hardening (same phase):

- [x] **Per-server backup path allow/deny rules** — default deny OS roots; optional allow/deny prefixes on Backups page; enforced on add-source + `run_backup`.

- [x] **Built-in scheduler UI for container/OS patch apply** — Edit server → Schedules tab; opt-in, default off
- [x] **Token REST API (v1).** Admin-managed Bearer tokens (`ph_…`); scopes `read`/`jobs`/`edit`/`files` + optional `feature:*`; IP/CIDR allowlist; `PATCH …/features`; docs in [docs/API.md](docs/API.md) + `/docs`. Hosted MCP is `POST /mcp` on this app (same Bearer token). stdio `piherder-mcp` is the optional fallback. `trigger_job` matches that jobs POST list (`host_reboot`, the stack actions on the list, template deploy and redeploy). stdio package **[0.4.4](https://github.com/bjorngluck/piherder-mcp/releases/tag/v0.4.4)**.
- [x] **Webhook / notification integration** — env `WEBHOOK_*` on new alerts + job finish; optional **Web Push** (VAPID) on new open notifications — see [PWA/push plan](docs/FEATURE_PLAN_PWA_PUSH_NOTIFICATIONS.md)
- [x] **Per-server OS-patch and container-patch apply cron** — APScheduler enqueues Celery `exclusive_job` (default queue); only-if-updates; skip if job active; audit as system/scheduler. A web recycle does not fail the row. A worker recycle fails a **running** apply. SSH down stays pending until the host answers or the Settings wait elapses.
- [x] **OS update check schedule (check-only)** — apt upgradable count + reboot flag; no auto-upgrade — see [feature plan](docs/FEATURE_PLAN_IAM_2FA_UPDATES_NOTIFICATIONS.md)
- [x] **Container update check schedule (check-only)** — pull + image ID compare; no `up -d` — see [feature plan](docs/FEATURE_PLAN_IAM_2FA_UPDATES_NOTIFICATIONS.md)
- [x] **In-app notification center** — bell, dismiss, deep links (OS/container updates, reboot pending, failed backups); separate from AuditLog — see [feature plan](docs/FEATURE_PLAN_IAM_2FA_UPDATES_NOTIFICATIONS.md)
- [x] **PWA + Web Push** — manifest, service worker, install banner; VAPID subscriptions + per-user prefs; iOS Home Screen path (16.4+); trusted TLS via volume-mounted certs + `PIHERDER_HOSTNAME` — [feature plan](docs/FEATURE_PLAN_PWA_PUSH_NOTIFICATIONS.md) · [DECISION_IOS_PUSH.md](docs/DECISION_IOS_PUSH.md)
- [x] **Job queue visibility** — server detail Jobs panel (card feed); fleet **Jobs** page (`/jobs`) with filters, date range, pagination, detail modal; `GET /servers/{id}/jobs` + `GET /jobs/{id}`
- [x] **Alembic migrations** — `migrations/` + startup `alembic upgrade head` (replaces bulk runtime ALTER loop); revisions through `006_docker_inventory`
- [x] **Test suite (pytest)** — path policy, OS patch, container summary, encrypt, apply steps, password policy, restore policy, RBAC helpers + sole-admin + `get_current_user` mutate gates, apply-schedule skip/busy/enqueue, job progress/`job_public_dict`, docker inventory, metrics, multifile (`tests/`)
- [x] **Container patch live progress** — per-project log lines + JobHold modal; success based on failed list; post-patch image recheck
- [x] **Docker container expand** — full mount paths via `docker inspect`; per-mount host usage via `du`; container size labeled as writable+image (not volumes)
- [x] **Audit pagination** — 10 / 20 / 50 per page with filters preserved
- [ ] Pre-built Docker Hub / GHCR image published and documented
- [x] **`docker-compose` example with sensible defaults** — relative `./backups` (not `~/`); documented volumes

---

## Phase 3 — Multi-user & advanced Docker

- [x] **User profile / IAM** — display name, email change, avatar, password change; lock open registration after first user — see [feature plan](docs/FEATURE_PLAN_IAM_2FA_UPDATES_NOTIFICATIONS.md)
- [x] **Role-based access (admin / operator / viewer)** — `User.role`; viewers read-only except self-service; operators run fleet jobs; admin manages roles at `/auth/users`
- [x] **User admin** — create user (password generator, strength meter, policy, one-time copyable invite); delete with modal confirm; sole-admin protection
- [x] **Password policy** — min 10 + upper/lower/digit; soft max ~72 **characters** (storage); human-readable form text; enforced on register, change password, admin create; admin-created users **must change password on first login**
- [x] **Force 2FA (global)** — Settings → Security policy `force_2fa`; blocks fleet UI until TOTP enabled
- [x] **Multi-user audit attribution** — audit rows store `user_id`; UI shows display name + email; scheduled jobs labeled “system / scheduler”
- [x] **Compose multi-file project support** — load/edit/deploy compose + override + `.env` + Dockerfile; merge-on-save version snapshots
- [ ] Image update notifications (changelog links) — partial: image ID / digest compare already drives checks + in-app alerts
- [x] Fleet-wide dashboard (patch status across all servers) — dashboard table + summary from last check fields
- [x] **Backup restore wizard** — Backups page: dry-run reverse rsync per source, confirm to apply; path policy enforced; audit `backup_restore`
- [x] Rate limiting on auth endpoints (basic in-memory on login/2FA)
- [x] **Optional app-based 2FA** — TOTP + backup codes + optional trusted device (30d, revocable) — see [feature plan](docs/FEATURE_PLAN_IAM_2FA_UPDATES_NOTIFICATIONS.md)

### Security model (multi-user notes)
| Control | Behaviour |
|---------|-----------|
| Roles | `admin` / `operator` / `viewer` — mutating HTTP methods blocked for viewers (except self-service) |
| Sole admin | Cannot demote or delete the last admin |
| Admin create user | Temporary password + invite copy; `must_change_password` until first reset |
| Force 2FA | Herder config `force_2fa`; onboarding redirect to `/auth/force-2fa` |
| Scheduled jobs | Audit `user_id=null` → UI “system / scheduler” |

Full admin reference: [docs/ADMIN.md](docs/ADMIN.md).

---

## Phase 4 — Production readiness (v0.2 / Horizon 0)

Carried refinements + ship blockers for a clean install story. Detail: [docs/ROADMAP_ECOSYSTEM.md](docs/ROADMAP_ECOSYSTEM.md).

- [x] **Prometheus metrics exporter** — `GET /metrics` (optional `METRICS_TOKEN`); fleet/job/notification/backup gauges
- [x] Mobile-friendly responsive pass (UI unification 2026-07)
- [x] **Docker inventory cache** — DB snapshot (`docker_inventory_*` on Server); L1 SSH refresh in background
- [x] **Server Edit IA** — tabbed Edit modal (General / Features / Schedules)
- [x] **Feature hard-hide** — dest cards, host status chips, and ⋯ actions only for enabled features
- [x] **Token REST API** — admin-managed API tokens; `/api/v1` fleet read + job triggers
- [x] **Compose volume defaults** — `./backups`, `./piherder_backups`, `./piherder_data`, `./certs`
- [x] **Production ADMIN section** — TLS, upgrades, metrics, webhooks, API tokens
- [x] **Git tag `v0.2.0`** + release notes, [docs/RELEASE_v0.2.0.md](docs/archive/v0/RELEASE_v0.2.0.md)
- [x] **Git tag `v0.3.0`** + release notes, [docs/RELEASE_v0.3.0.md](docs/archive/v0/RELEASE_v0.3.0.md)
- [x] Pre-built multi-arch image on Docker Hub + README/compose pull path (`bjorngluck/piherder:latest`; process: [docs/PUBLISH_IMAGE.md](docs/PUBLISH_IMAGE.md))

---

## Phase 4b — Platform reliability & scale (v0.2.x / Horizon 0.5)

Implement **in order** after or alongside H0 image work. Not required to tag `v0.2.0`. Full notes: [docs/ROADMAP_ECOSYSTEM.md](docs/ROADMAP_ECOSYSTEM.md) § Horizon 0.5.

- [x] **Remote host dependency check**: probe `rsync` / sudo-or-plain rsync / `docker` / `apt` by enabled features; server detail + post-onboard/test; snapshot + chips; install hints only. The check does not install packages. Host tool bootstrap is a separate operator action on `v1.13.0-dev`.
- [x] **Settings → Status tab** — web, PostgreSQL, Redis, Celery (nodes + pool slots), APScheduler, mount free (fast); lazy backup-tree `du` + host folders; scheduled poll; notify on unhealthy; metrics from last check
- [x] **Multi-worker** — Redis per-server backup mutex; `CELERY_CONCURRENCY` (default 2 pool slots); parallel across hosts; cancel via `celery_task_id` + lock TTL on worker death

**Deployment decision (docs only — not a feature checkbox):** Compose is supported; Kubernetes and bare/local install remain under consideration only.

---

## Phase 5 — Integration hub (v0.3 / Horizon 1)

Read-mostly integrations: registry, status, deep links, **server / Docker / host-service bindings**. No full remote control of external products (create-monitor = H2).

**Plan:** [docs/FEATURE_PLAN_INTEGRATIONS.md](docs/FEATURE_PLAN_INTEGRATIONS.md) · **Ops:** [docs/ADMIN.md](docs/ADMIN.md) § Uptime Kuma / Grafana · **Release:** [docs/RELEASE_v0.3.0.md](docs/archive/v0/RELEASE_v0.3.0.md)

### Shipped — Uptime Kuma (H1 slice)

- [x] Integration registry (types + encrypted credentials + bindings)
- [x] **Catalog** nav (`/catalog` → Integrations; Templates second) — not under Settings
- [x] Uptime Kuma: **API key** + `/metrics` poll; TLS cert series; optional login for dashboard IDs
- [x] SSH reachability bindings + suggest matches; server list/detail chips; `/dashboard/{id}` deep links
- [x] Host service bindings (no Docker) + Docker project/container bindings
- [x] Per-server **Services** page (`/servers/{id}/services`) and fleet **Services** grid (`/services`)
- [x] Service logos (favicon discovery + upload); dashboard Services count tile
- [x] Down notifications + Web Push pref `integration_down`; scheduled poll
- [x] Herder backup includes integrations + bindings; pytest for metrics/bindings

### Shipped — Grafana (H1 / v0.3.0)

- [x] Grafana integration type + form (base URL, optional service account token)
- [x] Health poll (`/api/health`) + version/database chips
- [x] Dashboard inventory (`/api/search`) when token present
- [x] Server → dashboard bindings with **kinds** (metrics / containers / logs)
- [x] Query templates per kind (`var-` prefix; `{hostname_short}`, `{container}`, …)
- [x] Server detail Grafana rows; Docker **Grafana** chip + ⋯ menu + expanded-row links
- [x] Tabbed bind UI (clone/edit); kind preserved across poll/refresh
- [x] Scheduled poll with Kuma; herder backup + pytest

### Still open (Phase 5 remainder)

- [x] Multi Pi-hole (v6) + NPM connector + managed certificates (v0.5.0 workstream F)
- [x] HA / Frigate / n8n generic URL entries (v1.1 Int-gen — bookmark + probe + Services chips)

---

## Phase 6 — Service templates (v0.4 foundation → v0.5.0 RC / Horizon 2)

**Shipped foundation:** [docs/PLAN_v0.4.0.md](docs/archive/v0/PLAN_v0.4.0.md) · [docs/FEATURE_PLAN_TEMPLATES.md](docs/FEATURE_PLAN_TEMPLATES.md) · [docs/RELEASE_v0.4.0.md](docs/archive/v0/RELEASE_v0.4.0.md)  
**Active plan:** [docs/PLAN_v0.5.0.md](docs/archive/v0/PLAN_v0.5.0.md)  
**Decision:** All post-`v0.3.0` work for the foundation shipped in **`v0.4.0`** (bug IDs B01… in PLAN §2).  
**Production path:** ~~v0.4.0~~ **done** → ~~**v0.5.0**~~ **tagged** (ops + polish + first RC; former v0.4.x folded in).

### Post–v0.3.0 quality (shipped in v0.4.0)

- [x] **B01** Docker Deploy surfaces pull/up results (audit + banner; was silent success)
- [x] **B02** Successful Deploy clears pending stack + resolves `container_updates` when none remain
- [x] **B03** UI: Check updates = pull only; Deploy applies
- [x] **B04** Jobs list Cancel works (modal already did)
- [x] **B05** Successful backup resolves `backup_failed` alert
- [x] **B06** Notification dismiss idempotent if already closed

### Templates foundation (shipped in v0.4.0)

- [x] Template schema (compose/checklist/variables; `{{VAR}}` render)
- [x] Variable types: string/port/password + **boolean** + **volume** (named / project bind / host path)
- [x] Builtin catalog + OOTB: NPM, Uptime Kuma, Pi-hole, Grafana (volume-aware pack)
- [x] Apply template to host (preview → confirm → audit); host picker + inventory counts
- [x] Desired state V1: secrets encrypted; view/edit + redeploy
- [x] Step-up 2FA for secret cleartext (unlock cookie); template deploy 2FA setting
- [x] From-host: pull compose/.env; parameterize volumes, ports, booleans, secrets
- [x] Docker: template-managed badge; gate full compose edit for template stacks
- [x] Deploy / redeploy / from-host wait modal (blocking feedback until SSH finishes)
- [x] Import own template; contribute via Issues/PR (docs)
- [x] Manual DNS checklist in post-deploy steps
- [x] Host secrets model: locked-down `.env` (`chmod 600`); PiHerder encrypted SoT (home production)
- [x] v0.9 ops: desired-files UI; always-write empty `.env`; host editor sidecars; **Accept host as desired**; structure (`compose_editor` / `host_sync` / `compose_project_files`); UI unify dense lists + map chrome

### Phase 6 → v0.5.0 (ops + polish + first RC)

Living detail: [docs/PLAN_v0.5.0.md](docs/archive/v0/PLAN_v0.5.0.md).

**Primary**

- [x] Template UX polish (redeploy volume editor, from-host edge cases, operator feedback)
- [x] Scheduled config drift vs desired state; alert + audit (manual + every 6h)
- [x] Migrate existing host `.env` into PiHerder (Import host .env on deployment)
- [x] Restore service from backup (matched sources) + apply last known config from PiHerder
- [x] Production user wiki + dev wiki scaffold (MkDocs Material under `wiki/`; real screenshots + Pages go-live ongoing)
- [x] Docker Hub multi-arch image publish (`bjorngluck/piherder:0.5.0` / `latest`)
- [ ] RC freeze bar (pytest, smoke, security of secret paths)

**Fleet ops polish (workstream E — landed in v0.5.0 track)**

- [x] Exclusive OS/container jobs per host (no double-run; API **409** + existing job)
- [x] Reboot reliability (deferred background reboot; no hang when rebooting herder host)
- [x] Servers list bulk actions (check/upgrade OS, check/patch containers, backup; feature-flag aware)
- [x] Docker full editor navigation (⋯ **Full editor…** + quick-edit link)
- [x] Backup complete audit + app timezone display (Audit/Jobs/Notifications/fleet)

**UI polish (RC cycle — non-blocking for freeze bar)**

- [x] Ops-hero layout contract + mobile orientation reflow + Network fabric refresh
- [x] Login / register (mesh, closed-reg invite copy) + password policy wording
- [x] Fleet Services + host Services / Docker / Backups / server detail heroes and cards
- [x] Compose full-editor wrap gutters; docker logs/build branding; audit compact pulse
- [x] Account full-width hero + card grid (aligned with other ops pages)
- [x] Open source **MIT** license + README / CONTRIBUTING

**Stretch quality G + audit IP H**

- [x] **B07** Docker stack Check/Deploy as Jobs + live log (`docker_stack_check` / `docker_stack_deploy`)
- [x] **B08** Service logos in herder self-backup
- [x] **B09** Web Push on auto-resolve of alerts
- [x] **Audit `client_ip`** on every request-driven event (Caddy XFF; login + token audits; job IP snapshotted for Celery)

**Nice-to-have in same tag**

- [ ] Git template catalog pull
- [x] NPM integration connector (proxy hosts RO, bindings, encrypted certs + PEM upload + deploy/renew)
- [x] Template deploy as Jobs + live log (v0.6 track; stack path earlier)

**Deferred (post-0.5 / Horizon 3)**

- [ ] Advanced host secret stores (Swarm/vault/sealed)
- [ ] Provider actions: Kuma create monitor

---

## Phase 6.5 — Host lifecycle & operator console (Horizon 2.75 · v0.6.0+)

**v0.8.0 release:** [docs/RELEASE_v0.8.0.md](docs/archive/v0/RELEASE_v0.8.0.md) · [docs/PLAN_v0.8.0.md](docs/archive/v0/PLAN_v0.8.0.md) · **v0.9.0:** [docs/PLAN_v0.9.0.md](docs/archive/v0/PLAN_v0.9.0.md) · Design: [docs/FEATURE_PLAN_HOST_LIFECYCLE.md](docs/FEATURE_PLAN_HOST_LIFECYCLE.md) · [docs/FEATURE_PLAN_LAN_NMAP.md](docs/FEATURE_PLAN_LAN_NMAP.md) · Prior: [PLAN_v0.7.0.md](docs/archive/v0/PLAN_v0.7.0.md) · [ROADMAP H2.75](docs/ROADMAP_ECOSYSTEM.md#horizon-275--host-lifecycle--operator-console-post-rc).

**Shipped on 0.6 track:** Kuma coverage (H3); runtime topology (H2); Docker bulk (P1); template deploy Jobs; cert first-setup + presets + self-managed edge map + stage_sudo.  
**v0.7.0 tagged:** add-host wizard (P2); **Playwright E2E** Phase A + Phase B wizard; topology annotations + compose sets; drift-check Job.  
**v0.8.0 tagged:** LAN Discovery (nmap) N0–N10; stale cleanup; screenshot pack; ~50% unit coverage; brand refresh.

- [x] **P1** Docker project bulk Stop all / Start all / Restart all (Jobs + Audit + confirm) — *done 2026-07-18*
- [x] **P2** Wizard-driven add-host onboarding (orchestrate existing SSH / features / DNS steps) — *v0.7.0*
- [x] **E2E** Playwright Phase A (shell) + Phase B (wizard journeys) + B6 viewer RBAC — *v0.7.0 / v0.8.0*
- [ ] **P3** Richer host stats + healthchecks + **allowlisted** remote commands (no free shell) — *post-0.8 capacity*
- [ ] **P4** Bootstrap scripts (piherder user/permissions) + hostname + Pi-hole A handoff; first-boot enrollment **token** (no open join) — *post-0.8*
- [ ] **P5** Web SSH console — server-side key injection only; step-up 2FA; kill switch; optional / high bar — *later*

## Phase 7 — Ecosystem depth (post-v0.5 / Horizon 3)

- [x] **Network maps / DNS fabric** (v0.5.0) — host `dns_name` A records; `ServiceDnsRecord` (CNAME or host-identity A); Catalog → **Network** hub + Hosts map `/dns/physical` (Internet→router→LAN→hosts, cloud hosts, Kuma on router/WAN) + Path map `/dns/logical`; Pi-hole adopt (duplicates = ok); node + path focus; viewBox zoom; mobile list-first + Hide map + Full screen (hamburger exits fullscreen); GET-safe topology; external checklist — [wiki](wiki/integrations/dns-fabric.md) · package `app/services/dns_fabric/`
- [x] **Runtime topology / stack deps** (v0.6 track) — dual altitude: path maps + Stack panel + map expand; compose graph; `RuntimeEdge` suggest/accept/manual; container order → column L→R; Coverage + bound-container down alerts — [FEATURE_PLAN_RUNTIME_TOPOLOGY.md](docs/FEATURE_PLAN_RUNTIME_TOPOLOGY.md)
- [x] **Cert RC2 UX** (v0.6 track) — first-cert setup; map presets; stage_sudo; self-managed Caddy edge mapping + renew re-apply; Grafana UID 472 cookbook
- [x] **Topology annotations** (0.7) — fixed category/tags vocab, visual service stacks within compose project, exact project match, map columns from category vocab ([FEATURE_PLAN_RUNTIME_TOPOLOGY.md](docs/FEATURE_PLAN_RUNTIME_TOPOLOGY.md) § 12c)
- [ ] Per-project column profiles / explicit link-to-column layout (topology residual)
- [x] **LAN discovery (nmap-class)**, opt-in LAN CIDR scan, network view, Hosts overlay, map identity + wiki screenshots, **v0.8.0 tagged** ([RELEASE_v0.8.0.md](docs/archive/v0/RELEASE_v0.8.0.md) · [FEATURE_PLAN_LAN_NMAP.md](docs/FEATURE_PLAN_LAN_NMAP.md)); operator chrome polish continues in [PLAN_v0.9.0.md](docs/archive/v0/PLAN_v0.9.0.md)
- [ ] Cloudflare DNS automation from template hints / fabric
- [ ] Pi-hole / NPM write paths beyond local DNS (full proxy host CRUD, lists, etc.) — **v1.4 M-npm** is backend retarget only
- [x] Service migrate host→host; destructive service remove — **v1.4.0 tagged**; **v1.5.0** Move on Celery (web recycle safe) ([RELEASE_v1.5.0.md](docs/RELEASE_v1.5.0.md) · wiki [Move a service](wiki/docker/service-migration.md))
- [x] Reports layout (**N3a**) — pin / hide / reorder `/reports` cards; cookie `ph_reports_layout` — **v1.5 Should** on `v1.5.0-dev`
- [x] Reports Move jobs card (**N3b**) — count / fail / last dest from `service_migrate` Jobs — **v1.5 stretch** on `v1.5.0-dev`
- [ ] Expanded curated pack (Frigate, HA, n8n, media, …)
- [ ] Plugin hooks / event webhooks (`job.completed`, `server.added`, …) — prefer REST + n8n over code exec
- [ ] Ansible inventory / cloud-init bootstrap for new Pis (overlaps H2.75 P4 imaging depth)
- [x] Home Assistant: HACS integration on HA (fleet + host devices + fleet Lovelace card; container/service/disk sensors from snapshots; details in PiHerder) — **v1.6.0 tagged**, plugin **0.2.4** ([PLAN_v1.6.0.md](docs/PLAN_v1.6.0.md) · [FEATURE_PLAN_HOME_ASSISTANT.md](docs/FEATURE_PLAN_HOME_ASSISTANT.md) §7). **v1.7 HA-cards** (plugin **0.3.0**: host, updates, and resources cards, plus `host_reboot`) signed on `v1.7.0-dev` at code freeze 2026-09-28. The 24-hour chart does not draw ([RELEASE_v1.7.0.md](docs/RELEASE_v1.7.0.md)). **v1.8.0** replaces that with plugin **0.4.4** (one card, history click, one-service start/stop/restart/update; walk and pictures on **0.4.3**). **v1.9 train:** plugin **0.5.0** adds Move, fleet-jail Files, and stop project, poll-only. Published MCP adapter **0.3.1** accepts those four job types. Operator QA signed 2026-10-02. The v1.10 train, including SMB **Copy now**, OneDrive, and agent sign-in, was signed 2026-10-04. Screenshots were wired 2026-10-05. Package **1.10.0**. Tag **v1.10.0**. [PLAN_v1.10.0.md](docs/PLAN_v1.10.0.md).
- [ ] Optional AI (OpenAI-compatible BYO; off by default; no private keys in prompts)
- [ ] Community: Discord + Discussions; project website / clickthrough

---


## Architecture

```mermaid
flowchart TB
    Browser["Browser (HTMX + Alpine)"] -->|HTTPS| Caddy
    Caddy --> FastAPI["FastAPI (web)"]

    subgraph Core["Core Services (Docker Compose — supported)"]
        FastAPI --> DB[(PostgreSQL)]
        FastAPI --> Scheduler["APScheduler (cron)"]
        FastAPI --> Celery["Celery worker(s) — backups, Move, exclusive jobs"]
    end

    Scheduler -->|backup, patch/check, stale cleanup| Celery
    Scheduler -->|host facts| FastAPI
    Celery -->|reads/writes| DB
    Celery -->|Paramiko SSH + rsync/docker/apt| PiFleet["Remote Pi fleet"]
    FastAPI -->|console, files, retention, herder backup, host facts| PiFleet

    FastAPI -->|DB reads for UI| DB
    FastAPI -.->|progress polling via Job.details| Celery
```

Deployment: **Docker Compose** is the committed topology. Kubernetes and local/bare install are under consideration only (see [ROADMAP_ECOSYSTEM.md](docs/ROADMAP_ECOSYSTEM.md)). Celery concurrency defaults to 2 with a Redis per-server backup mutex (see multi-worker in the roadmap). Exclusive jobs (`os_patch`, container patch, update checks, stack and template jobs, `host_reboot`) use the same default queue and do not take that mutex. `retention`, `herder_backup`, and host-facts snapshots stay in the web process. nmap stays on `celery-worker-nmap`.

**Key flows (technical view):**

```mermaid
flowchart TD
    UI["UI: Run Backup (servers list / detail / backups page)"] -->|POST /servers/:id/run/backup| Router["FastAPI router<br/>X-PiHerder-Async: 1"]
    Router -->|create_job_and_run| JobSvc["jobs service"]
    JobSvc -->|AuditLog + Job row| DB[(DB)]
    JobSvc --> Celery["Celery / background: run_backup()"]

    Celery --> Detect["Detect remote rsync path"]
    Detect --> Probe{"SSH user == root or HAOS?"}
    Probe -->|yes| Plain["use plain rsync"]
    Probe -->|no| Sudo["use sudo -n rsync<br/>--rsync-path sudo -n rsync"]

    Sudo --> Rsync["run rsync per source<br/>(delta + --delete, progress)"]
    Plain --> Rsync

    Rsync --> Check{"backup_succeeded() ?<br/>(all rc==0 + no errors)"}
    Check -->|yes| Success["status=success<br/>last_backup_at = now<br/>size via du -sb"]
    Check -->|no| Fail["status=failed<br/>error = backup_failure_message()"]

    Success --> FinalOK["finalize Job + AuditLog (success)"]
    Fail --> FinalFail["finalize Job + AuditLog (failed)<br/>do not touch last_backup_at"]

    UI -.->|GET /servers/:id/backup-progress| Progress["prefers DB Job.details<br/>(job_id=...)"]
    Progress --> UI
```

**Stack:** FastAPI · SQLModel · PostgreSQL · Paramiko · cryptography (Fernet) · Jinja2 · Tailwind (vendored) · HTMX · Alpine · Caddy

The diagrams above reflect current behavior: DB-backed progress and jobs, per-source rc checking for success/failure, automatic plain rsync for root/HAOS, and `last_backup_at` only updated on true success.

**Herder self-backup flow (technical):**

```mermaid
flowchart TB
    Config["/herder-backups UI<br/>(schedule + manual)"] -->|POST| Main["main.py handlers"]
    Main -->|sync schedule| APS["APScheduler"]
    APS -->|periodic| Job["schedule_herder_backup_job"]
    Job --> HB["herder_backup.create_herder_backup()"]
    HB -->|tar.gz + json| Disk["/herder_backups<br/>(host volume)"]
    Main -->|manual + preview| Disk
    Disk --> Restore["restore_herder_backup(dry_run/apply)"]
    Restore -->|upsert servers/keys/audit| DB[(DB)]
    Main -->|AuditLog| DB
```

---

## Security model

| Asset | Protection |
|-------|------------|
| `PIHERDER_MASTER_KEY` | Host `.env` only — never committed |
| SSH private keys | Fernet-encrypted in DB; decrypted in-memory per job |
| SSH passwords (optional) | Fernet-encrypted; discouraged; clear after key deploy |
| One-time sudo password (`host_bootstrap`) | Fernet-encrypted in the broker only until a worker picks it up, acked on receipt, expires after 120 seconds, never retried or redelivered, and never logged. A worker crash marks the job failed and the operator reruns with a fresh password. If no worker takes the message, the pending job fails with `expired before a worker picked it up, rerun with a fresh password`. A second bootstrap while one already holds the host fails at once with `another job holds this host, rerun when it finishes`, and the password is not queued. Not stored on the job row or the audit row |
| User passwords | bcrypt; policy min 10 + upper/lower/digit; soft max ~72 characters; admin-created users forced reset on first login |
| 2FA | TOTP secret Fernet-encrypted; hashed backup codes; optional trusted device cookie; optional global force-2FA |
| Sessions | JWT (HS256) cookie via PyJWT + cryptography |
| Transport | HTTPS via Caddy + volume-mounted PEMs (or `Caddyfile.dev` self-signed for local) |
| Hosted MCP volume prune | Hosted MCP prune_volumes dry-run needs edit. confirm true also needs destructive and approval_skip. edit does not include those scopes. Without approval_skip, propose_volume_prune creates a job a person approves. Agents should dry_run first and get a human OK. Use a token without destructive, or without the docker feature, if you don't want a delete. |

**SSH onboarding helpers:** `app/services/ssh_onboarding.py` (deploy / rotate / least-priv). Least-priv automation targets **Debian / Pi OS / Ubuntu** only; HAOS gets copy-paste guidance.

---

## Legacy script parity

PiHerder ports logic from these battle-tested scripts:

| Legacy script | PiHerder equivalent |
|---------------|---------------------|
| `backup_script.sh` | Per-server backup job |
| `backup_cleanup.sh` | Retention job |
| `docker-cluster-update.sh` | Container patch job |

Configurable per-server fields that map 1:1: `backup_paths`, `docker_base_dir`, `excluded_projects`, `retention_days`.

---

## Linking this spec to a GitHub Project

1. Push this repo to [github.com/bjorngluck/piherder](https://github.com/bjorngluck/piherder).
2. Create a new Project (user or org) on GitHub.
3. **Link the repository:** Project → Settings → Linked repositories → add `bjorngluck/piherder`.
4. **Create issues** from unchecked Phase 2–4 items above (copy title + acceptance criteria).
5. **Add issues to the project board** and group by Phase column or Milestone.
6. Pin `SPEC.md` in the repo README (already linked) for contributors.

---

## Current release (`v1.15.0`)

Package is **1.15.0**. About and the footer say **1.15.0** after web is recreated from this image. Image tags `1.15.0` / `1.15` / `latest` are `sha256:078ff16f8fae36add935efb67dfa692a4e72d05542e95cd6d62f741d99a52e2a`. Pin `1.14.0` stays that release. Notes: [docs/RELEASE_v1.15.0.md](docs/RELEASE_v1.15.0.md). Plan: [docs/PLAN_v1.15.0.md](docs/PLAN_v1.15.0.md). Walks: [docs/QA_v1.15.0.md](docs/QA_v1.15.0.md), signed 2026-12-06. Pull request [#101](https://github.com/bjorngluck/piherder/pull/101) is merged. Tag **v1.15.0**.

Open train is `v1.16.0-dev`. Package stays **1.15.0**. Plan: [docs/PLAN_v1.16.0.md](docs/PLAN_v1.16.0.md). Not tagged. Walks are [docs/QA_v1.16.0.md](docs/QA_v1.16.0.md) and are not signed. Draft body is [docs/PR_v1.16.0.md](docs/PR_v1.16.0.md). Published adapter stays **0.4.4**. The unreleased adapter **0.4.5** line lists `prune_volumes` and is not tagged.

Hardening only. A weak database password or a Redis password gap keeps the process up and shows a notice on every page, including login. A host alerts as unreachable only after it has gone quiet for the Settings wait. The date the host was added is not an answer. `GET /ready` checks the database, Redis, and migration head. CI coverage fail-under is **90**. Issue [#71](https://github.com/bjorngluck/piherder/issues/71) is design only. Issues stay open until the release close.

## Previous release (`v1.14.0`)

Tag **v1.14.0**. Package **1.14.0**. Hub `latest` stays this image until **1.15.0** publishes. Pin `1.13.0` stays that release. Notes: [docs/RELEASE_v1.14.0.md](docs/RELEASE_v1.14.0.md).

## Previous release (`v1.13.0`)

Package **1.13.0**. Tag **v1.13.0**. Pin `1.13.0` stays that release.

Must and Should are on `v1.13.0-dev`: restore ownership (`.piherder-ownership.json`, numeric `uid`, `gid`, and octal `mode`, `setuid` and `setgid` stripped), a possible NIC change with **Replace stale MAC** ([#50](https://github.com/bjorngluck/piherder/issues/50)), the one-shot token cookie `api_token_once`, host tool bootstrap and feature preflight (`POST /servers/{id}/host-deps/bootstrap`, exclusive Celery job `host_bootstrap`, optional `bootstrap_username` when the fleet user is already restricted `piherder`, feature-gated `rsync` and official `docker-ce` for `ubuntu`, `debian`, and `raspbian`, `confirm_docker_bootstrap`, a fresh SSH check after `usermod`, audit action `host_bootstrap`, progress and errors inside the SSH access window), backup minutes across all 1,440 slots, Docker build-cache prune, per-host `docker_prune_schedule`, dangling image prune after a successful update, a 30 minute inventory refresh reset, inventory `update_available`, the stuck-queue alert and gauges, `GET /api/v1/alerts` and hosted `list_alerts`, an OAuth `client_name` suffix, orphaned running jobs, and `get_engine()`. Published adapter stays **0.4.3**. Hosted `/mcp` lists `list_alerts`, `prune_build_cache`, and `replace_stale_mac` ahead of that adapter. Host bootstrap is not on `/api/v1` or `/mcp`.

QA walks are signed 2026-10-25. Code freeze is set 2026-10-25. About Docker prune and Docker cleanup frames are wired 2026-10-26. Host bootstrap is wired. NIC change and the stuck-queue frames are wired. Pull request [#60](https://github.com/bjorngluck/piherder/pull/60) is open. Plan: [docs/PLAN_v1.13.0.md](docs/PLAN_v1.13.0.md). Walks: [docs/QA_v1.13.0.md](docs/QA_v1.13.0.md).

## Shipped train (`v1.14.0`)

Package is **1.14.0**. Tag **v1.14.0**. Image tags are `1.14.0` / `1.14` / `latest`. Pin `1.13.0` stays that release.

In the tree: missed-slot catch-up, Drive OAuth health, fleet summary, the mobile console sheet and Samsung Keyboard note, mute rules, HACS install wording, a pre-restore host snapshot with Undo, manifest file-count and byte checks, `GET /api/v1/servers/{id}/backup/restore-preview`, a compose git drift badge, and volume prune on the API and hosted `/mcp`. That preview is an SSH rsync dry-run of the local backup with a 120 second timeout. It does not show permission or owner-only changes. One preview at a time per host. A busy host returns 409. It does not write. It is not a hosted MCP tool. A retry keeps the first pre-restore snapshot until the restore succeeds or Undo runs. Undo uses rsync `--delete`. Free space is checked with statvfs before the host is copied. `admin_change` cannot be muted. The badge compares a checkout with the last fetched origin and does not fetch or deploy. Volume prune `dry_run` lists unused volumes and deletes nothing. `confirm` true writes one audit row and is not the scheduled prune. Plugin **0.5.4** and adapter **0.4.4** are already tagged. Adapter **0.4.4** does not list volume prune. The push-denylist workflow is in. Secret `PIHERDER_PUSH_DENYLIST` is set. Actions run 215 printed `push denylist clean`. Patterns stay off git. Plan: [docs/PLAN_v1.14.0.md](docs/PLAN_v1.14.0.md). Notes: [docs/RELEASE_v1.14.0.md](docs/RELEASE_v1.14.0.md). Walks: [docs/QA_v1.14.0.md](docs/QA_v1.14.0.md). Signed 2026-11-08. Screenshots are wired. Pull request [#70](https://github.com/bjorngluck/piherder/pull/70) is merged. Tag **v1.14.0**.

---

## License

**MIT** — see [LICENSE](LICENSE).

Open source; copyright **Bjorn Gluck**. Contributions under the same terms — see [CONTRIBUTING.md](CONTRIBUTING.md).