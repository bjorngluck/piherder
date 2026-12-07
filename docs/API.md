# PiHerder Automation API (`/api/v1`)

**Status:** v1 (admin-managed tokens)  
**Related:** [ADMIN.md](ADMIN.md) § API tokens · [ROADMAP_ECOSYSTEM.md](ROADMAP_ECOSYSTEM.md) · interactive OpenAPI at **`/docs`** and **`/openapi.json`**

This API is for **automation** (n8n, Home Assistant, scripts). Browser UI uses session cookies and is separate.

Home Assistant can consume these endpoints with a bearer token today. Managing an **HAOS host from PiHerder** (SSH / `ha` CLI) is separate path-1 product work — see [FEATURE_PLAN_HOME_ASSISTANT.md](FEATURE_PLAN_HOME_ASSISTANT.md) and wiki [HAOS hosts](../wiki/day-to-day/haos-hosts.md).

---

## Ownership model

| Question | Answer |
|----------|--------|
| Who creates tokens? | **Admins only** (Settings → **API management** → Tokens) |
| Per-user or shared? | **Instance-wide** (service / automation credentials) |
| Personal PATs? | Not in v1 — use service tokens named per integration |
| Audit | Jobs attribute to the **admin who created** the token when available |

---

## Authentication

```http
Authorization: Bearer ph_<secret>
```

- Secret is shown **once** at **create** or **rotate** (Settings UI has **Copy token** + a one-time **MCP / agent client config** snippet); only a hash is stored. The Settings redirect does not put the secret on the query string. The page reads a one-shot HttpOnly cookie `api_token_once` (5 minutes, JWT claim `ats`).
- Admins can **edit** name, scopes, and IP allowlist without rotating the secret.
- Optional **`expires_at`** (never / 30d / 90d / custom). Expired tokens fail Bearer lookup like revoked ones.
- **Rotate** issues a new secret; the previous value stops working immediately. Expiry is preserved.
- **Revoke** immediately if leaked (Settings or `DELETE /api/v1/tokens/{id}` with admin session).
- A browser MCP sign-in names the token from the OAuth `client_name` plus a 6 character hex suffix (`secrets.token_hex(3)`). The suffix is not the access token and not the `ph_oa_` prefix. The name is capped at 120 characters. Two agents that send the same client name do not share a token name.
- **MCP agent** mint preset in Settings suggests a `mcp-…` name and default scope `read` (add `jobs` / `edit` / `files` as needed). Hosted MCP is **`POST /mcp`** on this origin with the same Bearer token (not a query parameter). The one-time snippet is that URL plus `Authorization`. Set `PIHERDER_PUBLIC_URL` or the snippet host is `https://piherder.example.com` and the banner says so. An `http`/`https` `Origin` must match the request `Host` or that public URL; a Bearer token does not bypass it. Clients that omit `Origin` are unchanged. A client pointed at hosted `POST /mcp` can sign in in the browser instead of pasting a bearer. Optional stdio `uvx piherder-mcp` does not. It calls `/api/v1` with `PIHERDER_TOKEN` and does not refresh. See [wiki/operations/mcp.md](../wiki/operations/mcp.md).

### CORS (optional — browser clients only)

| Client | Needs CORS? |
|--------|-------------|
| n8n / Home Assistant / cron / curl (server-side) | **No** |
| PiHerder UI (same origin) | **No** |
| Browser app on another origin calling `/api/v1` | **Yes** — set env `CORS_ORIGINS` |

`CORS_ORIGINS` is a comma-separated **exact** allowlist (e.g. `https://n8n.example.com`). Empty (default) = CORS disabled. Wildcards (`*`) are rejected.

**CORS is not security for the API.** Every request is still validated on the backend:

1. Valid non-revoked Bearer token  
2. Required **scopes** / feature allowlist  
3. Optional **IP/CIDR** allowlist on the token  

Do not open CORS “to make it work” without also tightening token scopes and IP allowlists.

### IP / CIDR allowlist (optional)

Each token may list **allowed IPs or CIDRs**. Empty = any client IP.

Examples:

- `10.0.0.0/8`
- `192.168.1.50`
- `2001:db8::/32`

Client IP resolution is enforced in the **backend** on every authenticated API request:

1. `X-Forwarded-For` (first hop only)  
2. `X-Real-IP`  
3. TCP peer address  

**Proxy:** Bundled Caddy **overwrites** `X-Forwarded-For` / `X-Real-IP` with the true client IP (`{remote_host}`) so allowlists work for traffic on ports 8888/8443. Compose publishes web as **`127.0.0.1:8000` only** (not the LAN). A home-network proxy may pass the visitor address. There is no client-IP setting to fill in. A public peer is not trusted. Hitting the app port from an untrusted peer ignores spoofed `X-Forwarded-For`. Mismatch → **403** `Client IP not allowed for this API token`.

---

## Scopes

### Capability scopes

| Scope | Allows |
|-------|--------|
| `read` | `GET` catalog, health, servers, jobs |
| `jobs` | `POST /api/v1/servers/{id}/jobs` |
| `edit` | `PATCH /api/v1/servers/{id}/features` |
| `files` | Host Files (fleet identity only): list / download / upload / mkdir / rename / delete-empty. Not in default token scopes. Privileged Files, zip, edit, chmod, recursive delete stay **UI + 2FA**. Richer API Files is **under consideration for v1.4+**. |
| `admin` | GET `/api/v1/admin/users`, `/tokens`, and `/audit`. Off unless ticked. `read` does not include it. MCP sign-in cannot grant it. No write route. |

A token cannot be wider than the person who owns it. The owner is the admin role (`owner` is another name for that role). An operator can hold `read`, `jobs`, `edit`, `files`, and `destructive`. A viewer stays on `read`. `approval_skip` and `admin` stay with the owner. `feature:*` only narrows a token, so every role may set it. Demotion applies on the next call. A disabled owner makes the token fail. Deleting the owner revokes it. A token saved with no owner keeps the scopes that were stored.

### Feature allowlist scopes (optional)

If **no** `feature:*` scopes are present, the token may act on **all** features (still limited by capability scopes and the server’s feature flags).

If **any** `feature:*` scope is set, only those features are allowed for jobs and feature edits:

| Scope | Feature key | Jobs | Edit flags |
|-------|-------------|------|------------|
| `feature:backup` | `backup` | `backup`, `retention` | `backup` |
| `feature:os` | `os` | `os_patch`, `os_update_check`, `host_reboot` | `os_patch` |
| `feature:docker` | `docker` | `container_patch`, `container_update_check`, `container_start`, `container_stop`, `container_restart`, `container_redeploy`, `docker_stack_check`, `docker_stack_deploy`, `docker_stack_stop`, `docker_stack_start`, `docker_stack_restart`, `template_deploy`, `template_redeploy` | `docker` |

**Example least-privilege tokens**

| Use case | Scopes | IP allowlist |
|----------|--------|--------------|
| Grafana / status poller | `read` | monitoring subnet |
| MCP agent (read-only) | `read` | empty (roaming) or laptop LAN CIDR |
| n8n nightly backup only | `read`, `jobs`, `feature:backup` | n8n host |
| HA enable/disable docker ops | `read`, `edit`, `jobs`, `feature:docker` | HA host |
| Full automation (lab) | `read`, `jobs`, `edit` | private LAN CIDR |

---

## Endpoints

Base path: **`/api/v1`**

### Catalog & health

| Method | Path | Scope | Description |
|--------|------|-------|-------------|
| `GET` | `/api/v1` | `read` | Machine-readable scope/endpoint catalog + **this token’s** scopes |
| `GET` | `/api/v1/health` | `read` | `{ ok, scopes, allowed_features, client_ip, service_migrate }` |
| `GET` | `/api/v1/summary` | `read` | Fleet heartbeat: hosts, updates, jobs, alerts, plus resource **sums** `cpu_cores`, `memory_*_bytes`, `disk_*_bytes`, `containers`. DB snapshots only. Hosted `summary` calls this route. |
| `GET` | `/api/v1/fleet/summary` | `read` | Counts and states for hosts, open alerts, failed jobs, backups, Drive replication, and pending updates. Optional `since` is ISO-8601. Omitted means the current snapshot. Set, only areas that changed after that time are returned. A bad `since` is HTTP 400. Host ids are allowed. No addresses, tokens, webhook URLs, or filesystem paths. Does not replace `/api/v1/summary`. Does not SSH. Hosted `fleet_summary` calls this route. Adapter **[0.4.4](https://github.com/bjorngluck/piherder-mcp/releases/tag/v0.4.4)** lists that tool. Adapter **0.4.3** does not. A herder without this route returns 404. |

### Servers

| Method | Path | Scope | Description |
|--------|------|-------|-------------|
| `GET` | `/api/v1/servers` | `read` | List servers (`features` object). Optional `q`, `limit` (default **100**, max 100), `offset`. Response includes `total`, `limit`, `offset`. Previously unbounded. |
| `GET` | `/api/v1/servers/{id}` | `read` | One server |
| `GET` | `/api/v1/inventory` | `read` | Last Docker inventory for every host (DB snapshot, never SSH). Slim containers include `name`, `running`, `state`, `image`, `status` (uptime text), `project`, and `update_available`. `projects` lists each compose project and its images with `update_available` |
| `GET` | `/api/v1/servers/{id}/inventory` | `read` | Same snapshot for one host, plus `os_pretty`, `hardware`, `disk_*_bytes`. `projects` and each image include `update_available` |
| `GET` | `/api/v1/services` | `read` | Fleet service chips (`state` up/down) from stored monitor rows. Does not poll Kuma or NPM |
| `GET` | `/api/v1/servers/{id}/backup/restore-preview` | `read` | SSH rsync dry-run (`source`, optional `destination_id`). Without `destination_id` it diffs the local backup. With `destination_id` it diffs that chosen copy from a temporary folder that is removed before the response. `changes` lists relative paths (`create`, `update`, `delete`, `permission`, or `owner`). `ownership_step` is true when that tree has an ownership manifest. The preview does not apply it. `wrote` is false. It times out after 120 seconds. One preview at a time per host. A busy host returns 409 with detail `This host is busy`. A Redis error returns 409 with code `lock_unavailable` and a fixed message. It does not write to the host and does not take a rollback snapshot. Backups must be on for that host. A feature-restricted token also needs `feature:backup`. A bad source, a blocked path, a missing local tree, or an unavailable copy is HTTP 400. Not a hosted MCP tool |
| `PATCH` | `/api/v1/servers/{id}/features` | `edit` | Toggle feature flags |
| `GET` | `/api/v1/servers/{id}/files?p=` | `files` | List jail-relative directory (fleet) |
| `GET` | `/api/v1/servers/{id}/files/download?p=` | `files` | Download one file. Secret-looking names (`.env`, `*.key`, `id_*`, `*.pem`, `secrets`, and similar) are refused with 403 |
| `POST` | `/api/v1/servers/{id}/files` | `files` | Multipart upload (`file`, `p`) |
| `POST` | `/api/v1/servers/{id}/files/mkdir` | `files` | JSON `{p, name}` |
| `POST` | `/api/v1/servers/{id}/files/rename` | `files` | JSON `{p, src, dest}` |
| `DELETE` | `/api/v1/servers/{id}/files?p=` | `files` | Delete file or empty directory (recursive delete is UI-only) |

**Server object (summary)**

```json
{
  "id": 1,
  "name": "pi-media",
  "hostname": "pi-media.example.com",
  "features": {
    "backup": true,
    "os_patch": true,
    "docker": true
  },
  "os_type": "ubuntu",
  "os_id": "ubuntu",
  "os_pretty": "Ubuntu 24.04.3 LTS",
  "os_display": "Ubuntu 24.04.3 LTS",
  "hardware": "Raspberry Pi 5 Model B Rev 1.0",
  "arch": "aarch64",
  "os_updates_count": 0,
  "container_updates_count": 2,
  "reboot_pending": false,
  "last_backup_at": "2026-07-10T02:00:00Z",
  "backup_schedule": null,
  "effective_backup_schedule": "30 2 * * *",
  "backup_schedule_source": "fleet",
  "next_backup_run": "2026-07-11T02:30:00+02:00",
  "backup_scheduled": true,
  "host_status": "healthy",
  "host_status_seconds": 0,
  "alerts_open": 0,
  "alert_title": null,
  "alerts": []
}
```

`host_status` is `healthy`, `degraded`, or `unreachable`. Unreachable means the host has not answered for the quiet time. The default is 24 hours. Settings → Alerts changes that wait. Degraded means the latest answer is at least 15 minutes old, or at least one backup slot was missed. A host with no answer yet stays healthy. `host_status_seconds` is how long the host has been in that status. Both ship in **1.15.0**. The **1.14.0** image does not return them.

**PATCH body** (omit fields you do not want to change):

```json
{
  "backup": true,
  "os_patch": false,
  "docker": true
}
```

Server-side feature flags still gate jobs: you cannot run a backup job if `features.backup` is false on the server (enable it first with `edit`, or in the UI).

`GET /api/v1/servers/{id}/backup/restore-preview?source=/data/app` is a dry-run. Optional `destination_id` names a saved copy, and the diff is that copy. Permission and owner changes are listed. The body has `ok`, `dry_run` (true), `wrote` (false), `server_id`, `source`, `place`, `changes` (`path` and `action` of `create`, `update`, `delete`, `permission`, or `owner`), `change_count`, `truncated`, `summary`, `error`, `note`, and `ownership_step`. It times out after 120 seconds. One preview at a time per host returns 409 when that host is busy (`This host is busy`). A Redis error returns 409 with code `lock_unavailable` and the fixed message `The host lock is unavailable`. It does not include the host address or the local backup path. A real restore and Undo stay on the Backups page. They are not this route.

```json
{
  "ok": true,
  "dry_run": true,
  "wrote": false,
  "server_id": 1,
  "source": "/data/app",
  "place": null,
  "changes": [{"path": "app.db", "action": "update"}],
  "change_count": 1,
  "truncated": false,
  "summary": "Dry-run restore ok · /data/app",
  "error": null,
  "note": null
}
```

`backup_schedule` is the saved cron, or null. `effective_backup_schedule` is the cron that will run. `backup_schedule_source` is `host`, `fleet`, or null when backups are off. `next_backup_run` is the live job's next run. `backup_scheduled` is true when that job is registered, false only when backups are on, the scheduler is running, and no job is registered, and null when this process cannot see the scheduler. A saved schedule wins. Apply does not write `backup_schedule`. Hosted `list_servers` and `get_server` return these keys, and the tool text names `effective_backup_schedule`, `next_backup_run`, and `backup_scheduled`. The adapter returns the same JSON. The package that names those fields in its tool text ships with the herder.

### Deprecation

These v1 calls still work. There is no removal date, and `/api/v2` is not this release. A response on a marked route sends `Deprecation: Sun, 06 Dec 2026 00:00:00 GMT` and `X-PiHerder-Deprecation`. `GET /api/v1` lists the same codes under `deprecations`.

* `sync-job`. `POST /api/v1/servers/{id}/docker/volumes` and `POST /api/v1/servers/{id}/docker/build-cache` stay synchronous. PiHerder 2.0 runs each as a job and returns a job id. Docker prune, updates, and Move already return a job id.
* `confirm`. The `confirm` field on volume prune, Move, LAN Discovery scans, and device purge stays required. PiHerder 2.0 replaces `confirm` with a proposal a person approves.

Hosted MCP marks those `confirm` fields `deprecated` and says the same on `prune_volumes` and `prune_build_cache`. A `tools/call` for one of those tools sends the same headers. `propose_volume_prune` is the proposal path and is not marked.

### Jobs

| Method | Path | Scope | Description |
|--------|------|-------|-------------|
| `GET` | `/api/v1/alerts` | `read` | Open notifications (`limit`, `offset`). Dismissed and resolved rows are omitted. Each row has `id`, `type`, `severity`, `title`, `body`, `server_id`, `link_url`, `status`, `muted`, `created_at`, and `updated_at`. `muted` is true when a mute rule is active for that host or type. Hosted `list_alerts` calls this route. The route ships in **1.13.0**. `muted` ships in **1.14.0** |
| `GET` | `/api/v1/alert-mutes` | `read` | Mute rules. Each row has `id`, `kind` (`host` or `type`), `server_id`, `alert_type`, `starts_at`, `ends_at`, and `active`. One rule is one host or one alert type |
| `POST` | `/api/v1/alert-mutes` | `edit` | Create a rule (HTTP **201**). Body: `kind`, `server_id` or `alert_type`, optional `starts_at` and `ends_at` (ISO, UTC). A start without an end is rejected. Auth failures, OAuth problems, and backup failures cannot be muted. Audited as `alert_mute_created` |
| `PATCH` | `/api/v1/alert-mutes/{id}` | `edit` | Change the window only. Omit a field to leave it. `null` clears it. Audited as `alert_mute_updated` |
| `DELETE` | `/api/v1/alert-mutes/{id}` | `edit` | Delete the rule. The inbox row stays. Audited as `alert_mute_deleted` |
| `GET` | `/api/v1/jobs` | `read` | Fleet job list (`server_id`, `status_filter`, `job_type`, `active_only`, `limit`, `offset`) |
| `GET` | `/api/v1/jobs/{id}` | `read` | Job detail (`?detail=true` for longer log tail) |
| `GET` | `/api/v1/servers/{id}/jobs` | `read` | Jobs for one server |
| `POST` | `/api/v1/servers/{id}/jobs` | `jobs` | Trigger job (HTTP **202**) |
| `POST` | `/api/v1/servers/{id}/docker/prune` | `edit` | Start a `docker_prune` job (HTTP **202**). `prune_type` is `images`, `containers`, `both`, or `networks`. Unused volumes are not this job. Per-host `docker_prune_schedule` (empty means off, container patch required) starts `both` (dangling images and exited containers). Volumes stay off that schedule. About **View schedule** lists it. A missed slot opens `docker_prune_missed` |
| `POST` | `/api/v1/servers/{id}/docker/volumes` | `edit` for a dry run. `edit`, `destructive`, and `approval_skip` to delete | Prune unused Docker volumes (`docker volume prune -f`). Body `dry_run` true is a best-effort preview. It lists dangling volumes and sizes and deletes nothing. That set can differ slightly from what `docker volume prune -f` removes on newer Docker versions, and there is a small time gap between the dry run and the delete. It is not an exact match. confirm is not required then, and there is no audit row. `confirm` true deletes them and needs `destructive` and `approval_skip`. Neither scope is implied by `edit`. A confirm without them is HTTP 403 and does not name the volumes. Synchronous. One audit row, `docker_volume_prune`, with `source` (`ui`, `rest`, or `mcp`), deleted names, `bytes_reclaimed`, and `scope`. Not a `docker_prune` job and not scheduled. Dry-run first and get a human's OK. The host page queues a separate `docker_prune` job. Hosted `prune_volumes` calls this route. Adapter **0.4.4** does not list that tool. The unreleased adapter **0.4.5** line does. |
| `POST` | `/api/v1/servers/{id}/destructive-jobs` | `edit` | Propose an unused-volume prune. Body `action` is `volume_prune`. Optional `idempotency_key` returns the same job. HTTP 202 with `job_id` and `status` `pending`. Does not delete. A person approves it on the Jobs page, which then runs the delete. Hosted `propose_volume_prune` calls this route |
| `POST` | `/api/v1/servers/{id}/docker/build-cache` | `edit` | Prune the Docker build cache and the buildx cache (`docker builder prune -f`, then `docker buildx prune -f`). Synchronous. One audit row, `docker_build_cache_prune`. Not a `docker_prune` job and not scheduled. Hosted `prune_build_cache` calls this route. Ships in **1.13.0** |

**POST body**

```json
{
  "job_type": "backup",
  "source_filter": null,
  "os_steps": ["update", "upgrade", "autoremove"]
}
```

| `job_type` | Server feature required | Token feature scope if restricted |
|------------|-------------------------|-----------------------------------|
| `backup` | backup | `feature:backup` |
| `retention` | backup | `feature:backup` |
| `os_patch` | os_patch | `feature:os` |
| `os_update_check` | os_patch | `feature:os` |
| `host_reboot` | os_patch | `feature:os` |
| `container_patch` | docker | `feature:docker` |
| `container_update_check` | docker | `feature:docker` |
| `container_start` | docker | `feature:docker` |
| `container_stop` | docker | `feature:docker` |
| `container_restart` | docker | `feature:docker` |
| `container_redeploy` | docker | `feature:docker` |
| `docker_stack_check` | docker | `feature:docker` |
| `docker_stack_deploy` | docker | `feature:docker` |
| `docker_stack_stop` | docker | `feature:docker` |
| `docker_stack_start` | docker | `feature:docker` |
| `docker_stack_restart` | docker | `feature:docker` |
| `template_deploy` | docker | `feature:docker` |
| `template_redeploy` | docker | `feature:docker` |

That table is the allowlist (`JOB_FEATURE_KEY`). Anything else, including `docker_stack_down`, `docker_stack_remove`, `template_drift_check`, `service_migrate`, `service_migrate_undo`, and `service_migrate_dest_recover`, is **400** `Unsupported job_type`. Move is a separate route below. It is not this POST.

`source_filter` is the backup source name for `backup`. For `docker_stack_check`, `docker_stack_deploy`, `docker_stack_stop`, `docker_stack_start`, and `docker_stack_restart` it is the compose project path. `docker_stack_stop` runs `docker compose stop` for that path. It does not remove containers or volumes. `container_start`, `container_stop`, `container_restart`, and `container_redeploy` need that same path plus `service` (one compose service). They do not change the rest of the project. Redeploy is `docker compose up -d --no-deps --pull always` for that service. `template_deploy` and `template_redeploy` are on this allowlist, but this body has no template slug or variable values, so it does not start a catalog deploy. Those jobs still run from the template UI.

**Responses**

| Code | Meaning |
|------|---------|
| 202 | Job accepted (`job_id`, `status`, `job`) |
| 400 | Bad job type / feature disabled on server / empty edit body |
| 401 | Missing/invalid token |
| 403 | Missing scope, feature not allowed, or IP not allowed |
| 404 | Server or job not found |
| 409 | Job already active for this server — body includes existing `job` / `already_active`. Applies to `backup` and exclusive types (`os_patch`, `container_patch`, `host_reboot`, `os_update_check`, `container_update_check`, `docker_stack_check`, `docker_stack_deploy`, `docker_stack_stop`, `docker_stack_start`, `docker_stack_restart`, `template_deploy`, `template_redeploy`). `host_reboot` is also **409** while `os_patch`, `container_patch`, or `backup` is pending or running, and those three are **409** while a reboot is active. Clients should poll the returned job rather than retry-create. |
| 503 | e.g. Celery unavailable for backups |

**Exclusivity:** At most one **pending/running** job of each exclusive type per server. A second trigger does not start a parallel SSH session. `host_reboot` also waits for an OS patch, a container patch, or a backup on that host.

### Move

| Method | Path | Scope | Description |
|--------|------|-------|-------------|
| `POST` | `/api/v1/servers/{id}/moves` | `jobs` | Start a stop-first Move. HTTP **202** |

```json
{ "dest_server_id": 2, "project": "web", "confirm": true }
```

`project` is the compose project name, not a directory. `confirm` must be `true`. The source leftover is always **stopped**. This route does not accept source remove, port maps, bind overrides, or a destination rename. There is no undo route.

Gates: `jobs`, `feature:docker` when the token is feature-restricted, the docker flag on **both** hosts, and the herder Move surface (`PIHERDER_SERVICE_MIGRATE`, off in demo). Health field `service_migrate` is that surface. **404** when it is off. **400** when `confirm` is not true or the project name is a path. **409** when source or dest already has a stack, Move, or backup job — poll that job. The audit row stores this token and the client IP.

`POST /api/v1/servers/{id}/jobs` with `service_migrate` stays **400**. Hosted MCP `trigger_job` does not start a Move. Hosted `start_move` calls this route. There is no undo tool. Adapter **0.4.3** lists `start_move`. Adapter **0.3.1** does not.

Hosted MCP `trigger_job` uses this same list, including `container_start`, `container_stop`, `container_restart`, and `container_redeploy` (**v1.9** [DECISION_MCP_SVC.md](DECISION_MCP_SVC.md)). Those four require `service` and `source_filter`, the same body as this POST. It does not add `docker_stack_down`, `docker_stack_remove`, `template_drift_check`, Move, undo, nmap, the console, token admin, or stale-data cleanup. Move is `start_move`. A LAN Discovery scan is `read_discovery` and `start_discovery`. For a `docker_stack_*` job, `source_filter` is the compose project path. Feature flags and `feature:*` scopes still apply. Token gates stay `jobs`, `feature:docker` when the token is feature-restricted, and the server docker flag. Adapter **[0.4.4](https://github.com/bjorngluck/piherder-mcp/releases/tag/v0.4.4)** lists the four one-service types plus `fleet_summary`, `list_alerts`, `prune_build_cache`, `replace_stale_mac`, `prune_docker`, `start_move`, `read_discovery`, `start_discovery`, and the device tools. Adapter **0.4.3** lists the older set and does not list those four. Adapter **0.4.2** lists those tools and does not list `prune_docker`. Adapter **0.4.0** lists the four plus those three scan and Move tools and does not list the device tools. Adapter **0.3.1** lists the four and does not list those three. `uvx` at **0.2.0** does not list the four one-service types.

### LAN Discovery

| Method | Path | Scope | Description |
|--------|------|-------|-------------|
| `GET` | `/api/v1/discovery` | `read` | Saved ranges and the latest scan |
| `GET` | `/api/v1/discovery/{id}` | `read` | Recent scans and a short device list |
| `GET` | `/api/v1/discovery/{id}/runs/{run_id}` | `read` | One scan |
| `POST` | `/api/v1/discovery/{id}/scans` | `jobs` | Start a scan of the saved ranges (HTTP **202**) |
| `GET` | `/api/v1/discovery/{id}/devices` | `read` | Paged devices. `state`, `limit`, `offset` |
| `PATCH` | `/api/v1/discovery/{id}/devices/{device_id}` | `edit` | `display_name` and/or `state` (`known`, `new`, `ignored`) |
| `POST` | `/api/v1/discovery/{id}/devices/{device_id}/ignore` | `edit` | Hide the device |
| `POST` | `/api/v1/discovery/{id}/devices/{device_id}/unignore` | `edit` | Mark known. A linked device stays linked |
| `POST` | `/api/v1/discovery/{id}/devices/{device_id}/replace-stale-mac` | `edit` | Body `stale_device_id`. The path id is the new MAC row. Marks the stale row ignored and copies a non-empty display name, kind override, and notes. Ships in **1.13.0**. Hosted `replace_stale_mac` calls this route. Adapter **0.4.4** lists it. Adapter **0.4.3** does not |
| `POST` | `/api/v1/discovery/{id}/devices/{device_id}/link` | `edit` | Body `server_id` |
| `POST` | `/api/v1/discovery/{id}/devices/{device_id}/unlink` | `edit` | Device becomes known |
| `DELETE` | `/api/v1/discovery/{id}/devices/{device_id}?confirm=true` | `edit` | Purge one device. `confirm=true` is required. A linked device is **400** |
| `POST` | `/api/v1/discovery/{id}/devices/purge-stale?confirm=true` | `edit` | Purge offline devices. `confirm=true` is required. Linked devices stay |
| `POST` | `/api/v1/discovery/{id}/devices/{device_id}/scans` | `jobs` | Scan one device inside the saved ranges (HTTP **202**) |

```json
{ "confirm": true, "intensity": "discovery" }
```

`confirm` must be `true`. `intensity` is `discovery` (the default), `inventory`, `detailed`, or `deep`. The body cannot set targets or vulnerability scripts. The scan uses the CIDRs saved on that integration. **400** when Discovery is off, when no ranges are saved, or when `confirm` is not true. The response names the ranges. It does not include credentials, script output, or the scan file path. Hosted MCP `read_discovery` and `start_discovery` call the scan routes. Hosted `list_discovery_devices`, `rename_discovery_device`, `set_discovery_device_state`, `link_discovery_device`, `unlink_discovery_device`, `purge_discovery_device`, `purge_stale_discovery_devices`, and `scan_discovery_device` call the device routes. A rename leaves kind and map role alone. A new or offline device becomes known when it is named. A linked device cannot be marked new and cannot be purged. Purge has no undo. A one-device scan defaults to `deep`, must sit inside the saved ranges, and keeps vulnerability scripts off. The device payload is id, ip, hostname, display name, state, linked server, and last seen. No MAC, notes, or script output. Each write stores this token and the client IP. Adapter **0.4.4** lists the device tools, sends `confirm=true` on purge, and lists `replace_stale_mac`. Adapter **0.4.3** lists the device tools and sends `confirm=true` on purge, and does not list `replace_stale_mac`. Adapter **0.4.2** sends that query and does not list `prune_docker`. Adapter **0.4.1** lists the tools and omits that query. Adapter **0.4.0** lists the scan tools and does not list the device tools. Demo does not start a scan. Hosted `replace_stale_mac` calls the replace-stale-mac route. The tool is listed only when the token has `read` and `edit`. That action ships in **1.13.0**. Each device on `GET /api/v1/discovery/{id}/devices` includes `nic_change`. It is true for both rows in the pair: the new MAC, and the older non-ignored row with the same hostname and the same IP that has been stale for longer than one scan interval. The value is only that boolean. The replace path id is the new MAC. `stale_device_id` is the other row. The integrations list does not include that field. A replace body that is not that pair returns **400** with `That row is not a stale MAC for this device`. The audit action is `nmap_replace_stale_mac`.

### Stale data cleanup

| Method | Path | Scope | Description |
|--------|------|-------|-------------|
| `POST` | `/api/v1/maintenance/stale-data-cleanup` | `admin` | Queue fleet `stale_data_cleanup` (HTTP **202**). A `jobs` token is **403**. A feature-restricted token is **403** |

```json
{ "dry_run": false }
```

The token must have `jobs` and **no** `feature:*` scope. A feature-restricted token is **403**. This route is not an MCP tool. The queued audit and the finished audit both store that token (`api_token_id`, `api_token_name`) and the client IP. The worker copies them off the job, because the Celery task has no request.

### Admin read (Bearer `admin`)

| Method | Path | Scope | Description |
|--------|------|-------|-------------|
| `GET` | `/api/v1/admin/users` | `admin` | Users. No password hash, TOTP secret, or session version. `limit` default 50, max 100. |
| `GET` | `/api/v1/admin/users/{id}` | `admin` | One user. **404** when missing. |
| `GET` | `/api/v1/admin/tokens` | `admin` | API tokens. No secret, hash, or prefix. |
| `GET` | `/api/v1/admin/tokens/{id}` | `admin` | One token. **404** when missing. |
| `GET` | `/api/v1/admin/audit` | `admin` | Audit log, newest first. `details` is capped at 500 characters. `output_snippet` is omitted. `client_ip` is included. |
| `GET` | `/api/v1/admin/audit/{id}` | `admin` | One audit row. **404** when missing. |

A token with only `read`, `jobs`, `edit`, or `files` gets **403**. These GETs write an `api_read` row when read audit is on, at most one per token and path every 5 minutes. There is no POST, PATCH, or DELETE on this path, and no MCP tool.

### Token management (admin **session**, not Bearer token)

| Method | Path | Auth |
|--------|------|------|
| `GET` | `/api/v1/tokens` | Admin cookie/JWT |
| `POST` | `/api/v1/tokens` | Admin cookie/JWT |
| `DELETE` | `/api/v1/tokens/{id}` | Admin cookie/JWT |
| `POST` | `/herder-backups/api-tokens/test` | Admin cookie/JWT — body `{"token":"ph_…"}`; Settings **Test now** after create/rotate |

`POST` body example:

```json
{
  "name": "n8n",
  "scopes": ["read", "jobs", "feature:backup"],
  "allowed_cidrs": ["10.0.0.0/8"],
  "expires_preset": "90d"
}
```

Optional expiry fields: `expires_preset` (`none` | `30d` | `90d` | `custom`) and/or absolute `expires_at` (ISO-8601 UTC). Omit both for never.

MCP-oriented example:

```json
{
  "name": "mcp-laptop",
  "scopes": ["read"],
  "expires_preset": "30d"
}
```

Response includes `secret` **once**, plus `mcp_snippet` (hosted `/mcp` URL and Bearer header first, then the optional `uvx` block). Do not log or re-fetch the plaintext. Do not put the secret in the MCP URL.

---

## Examples

```bash
export PH_TOKEN='ph_…'
export PH_URL='https://piherder.example.com'

# Catalog
curl -sS -H "Authorization: Bearer $PH_TOKEN" "$PH_URL/api/v1" | jq .

# List fleet
curl -sS -H "Authorization: Bearer $PH_TOKEN" "$PH_URL/api/v1/servers" | jq .

# Enable OS feature then check updates
curl -sS -X PATCH -H "Authorization: Bearer $PH_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"os_patch": true}' \
  "$PH_URL/api/v1/servers/1/features"

curl -sS -X POST -H "Authorization: Bearer $PH_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"job_type":"os_update_check"}' \
  "$PH_URL/api/v1/servers/1/jobs"
```

### n8n

HTTP Request node: Method GET/POST, Header `Authorization` = `Bearer ph_…`, JSON body for POST/PATCH.

### Home Assistant

**v1.6:** first-class **HACS integration** (runs on HA) — Slice 1: fleet sensors, host devices, **Visit** = `{origin}/servers/{id}`, Lovelace **PiHerder fleet** card (`custom:piherder-dashboard-card`). Heartbeat `GET /api/v1/summary` (`read`) includes fleet resource sums. Host `os_pretty` / `hardware` / cpu / memory / disk / `container_count` from the host-facts snapshot. Slice **1b** read APIs: `GET /api/v1/inventory`, `GET /api/v1/servers/{id}/inventory`, `GET /api/v1/services` (stored snapshots only). Plugin [bjorngluck/piherder-ha](https://github.com/bjorngluck/piherder-ha) **0.2.4** is that read path. No start/stop. Operator: [wiki Home Assistant](../wiki/integrations/home-assistant.md). [FEATURE_PLAN_HOME_ASSISTANT.md](FEATURE_PLAN_HOME_ASSISTANT.md) §7 · [PLAN_v1.6.0.md](PLAN_v1.6.0.md). YAML `rest` remains possible. CORS is not required (HA Core is server-side). Prefer an IP allowlist for the HA host.

**v1.7:** Plugin **0.3.0** adds memory % and CPU load sensors, plus host, updates, and resources Lovelace cards. **v1.8:** plugin **0.4.4** is one card (Fleet, Host, Updates; the walk and pictures used **0.4.3**). Click a stat for Home Assistant history. The card keeps the selected host. **Start**, **Stop**, **Restart**, and **Update** act on one compose service (`container_start`, `container_stop`, `container_restart`, `container_redeploy`). `piherder_job_completed` is a Home Assistant bus event from the plugin poll, not a herder webhook and not a new `/api/v1` route. Writes go through HA services to the jobs and features routes above (including `host_reboot`). **v1.9 train:** plugin **0.5.0** stays poll-only. The card confirms Move (`POST /moves` above, `confirm: true`), fleet-jail Files (the `files` routes; delete confirms; not HAOS `/config`), and **Stop project** (`docker_stack_stop`, `docker compose stop`, not down or remove). Console, token admin, and nmap stay in the PiHerder UI. **Hosted MCP** is `POST /mcp` on this process (Streamable HTTP, stateless JSON, the same Bearer token). It does not add `/api/v1` routes. Tool names match [bjorngluck/piherder-mcp](https://github.com/bjorngluck/piherder-mcp): `read`, and `jobs` / `edit` / `files` when the token has them. The 1.7 tool list was those six types. On **v1.8.0**, MCP `trigger_job` matched the jobs POST list above except `container_start`, `container_stop`, `container_restart`, and `container_redeploy` (Home Assistant only). **v1.9** puts those four on hosted `trigger_job` with required `service` and `source_filter` ([DECISION_MCP_SVC.md](DECISION_MCP_SVC.md) · [PLAN_v1.9.0.md](PLAN_v1.9.0.md)). Package version stays **1.8.0** until that tag. `uvx piherder-mcp` remains an optional air-gapped client. Adapter **0.2.0** on PyPI is still the v1.8 list. The source on [piherder-mcp](https://github.com/bjorngluck/piherder-mcp) `main` adds the four types and is not tagged. **0.1.1** was the six-type build. The tool and type tables are on [wiki/operations/mcp.md](../wiki/operations/mcp.md). Operator page: [wiki/operations/mcp.md](../wiki/operations/mcp.md). **Jr-1** moved the remaining exclusive job types onto Celery and added `host_reboot` to that set. [PLAN_v1.7.0.md](PLAN_v1.7.0.md).

---

## Interactive OpenAPI

| URL | Description |
|-----|-------------|
| `/docs` | Swagger UI (entire app; focus on **api-v1** tag) |
| `/redoc` | ReDoc |
| `/openapi.json` | OpenAPI 3 schema |

Authorize with Bearer `ph_…` for try-it-out on automation routes. Token admin routes still need a logged-in **admin** session.

---

## Scope + server feature-flag enforcement

Every job trigger checks **all three** layers:

1. Capability scope (`jobs`)
2. Token feature allowlist (if any `feature:*` scopes are set)
3. Server feature flag (`features.backup` / `os_patch` / `docker` on that host)

Missing capability or feature allowlist → **403**. Server flag off → **400** with a clear “feature is disabled for this server” message. Feature edits require `edit` plus each affected feature allowlist scope before any flag is written.

Audit entries for API **mutations** record the **token name + id** (and the creating user when known), plus **`client_ip`** resolved from Caddy’s `X-Forwarded-For` / `X-Real-IP` (or TCP peer if hit direct). That covers job triggers, feature-flag patches, and host-file writes. Host-file list and download are audited too. Ordinary read GETs — catalog, health, summary, servers, inventory, services, and job reads — are not written to Audit. In the UI: **Settings → API tokens → Audit trail**, or **Audit → filter by API token** (list/detail show IP; search matches IP).

---

## Security notes

- Prefer **least scopes** + **feature allowlist** + **IP allowlist** for production automations.  
- Do not put tokens in public git or Discord.  
- Prefer TLS; tokens over plain HTTP on untrusted networks are stealable.  
- `/metrics` uses a separate `METRICS_TOKEN` (not the same as `ph_` tokens).  
- See [SECURITY.md](../SECURITY.md).
