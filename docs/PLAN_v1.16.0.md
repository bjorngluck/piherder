# PiHerder v1.16.0: ready for 2.0

**Status:** **Opened** 2026-12-06. Must, Should, and both Discover items are in the tree. The adapter 0.4.5 line lists `prune_volumes` and is not tagged. QA sheet is [QA_v1.16.0.md](QA_v1.16.0.md). Walks are not signed. Example frames are wired. No tag.

**Date opened:** 2026-12-06.

**Git branch:** `v1.16.0-dev`

**Package / image version:** package stays **`1.15.0`** until freeze. About and the footer stay **1.15.0**. Image tags `1.15.0`, `1.15`, and `latest` stay `sha256:078ff16f8fae36add935efb67dfa692a4e72d05542e95cd6d62f741d99a52e2a`. Pin `1.14.0` stays that release (`sha256:681ba3384f235d3e354c1320223a65c359c33c2478bd34dc3598723fae029334`).

**Theme:** a 1.x train that gets ready for 2.0. `/api/v2` is not this train. The scheduler can leave the web process as an optional service. A draft [PLAN_v2.0.0.md](PLAN_v2.0.0.md) stays a draft.

**Baseline:** shipped `main` at `2954209`. Tag **v1.15.0**. Pull request [#101](https://github.com/bjorngluck/piherder/pull/101) is merged. Pull request [#103](https://github.com/bjorngluck/piherder/pull/103) recorded the image digest.

**Milestone:** **v1.16.0** is not created. These issues are not on a milestone.

**Mode:** **Must, then Should, then Discover.** Must blocks the tag. Should is built on this train, and the tag can ship if that walk slips. Discover is capacity.

**Related:** [PLAN_v1.15.0.md](PLAN_v1.15.0.md) · [PLAN_v1.14.0.md](PLAN_v1.14.0.md) · [PLAN_v2.0.0.md](PLAN_v2.0.0.md) · [design/71-token-scopes.md](design/71-token-scopes.md)

> Opened 2026-12-06 from shipped `main` after **v1.15.0**. Package stays `1.15.0`. Must, Should, and both Discover items are in the tree. The adapter 0.4.5 line lists `prune_volumes` and is not tagged. Issues stay open until asked. Placeholders only (`host-a`, `example.com`).

---

## 0. Intent

v1.15.0 hardened the tree and did not add a feature theme. This train prepares the 1.x line for 2.0. It adds an opt-in destructive token scope, runs new destructive work as a job, warns on the v1 contracts 2.0 will change, and finishes the adapter gap left by v1.15.0.

`/api/v2` waits. Existing v1 calls stay synchronous, including volume prune. The published image stays **1.15.0** until a later ship ask.

Suggested build order: destructive scope, the job model for new destructive paths, approval, deprecation warnings, the adapter cut, command-audit redaction, the optional scheduler, then Discover if capacity remains.

---

## 1. Decision lock

Voted 2026-12-06. Tiers were not assigned before the vote.

### Must

| Tier | Lock |
|------|------|
| Must | **Destructive token scope.** Issue [#71](https://github.com/bjorngluck/piherder/issues/71). In the tree. Design is [71-token-scopes.md](design/71-token-scopes.md). Scope `destructive` is off by default. `dry_run` stays on `edit`. `confirm` true also needs `destructive`. Existing `edit` tokens do not gain it. A confirm without the scope is HTTP 403 and does not name the volumes. The audit row records `scope`. The issue stays open until the release |
| Must | **Adapter supply chain.** Issue [#96](https://github.com/bjorngluck/piherder/issues/96), adapter half only. In the tree on [piherder-mcp#10](https://github.com/bjorngluck/piherder-mcp/pull/10). CI installs from the lockfile, and Move, scan, and purge send the caller's `confirm`. Not tagged. Not herder code |
| Must | **`prune_volumes` on the adapter.** In the tree on the unreleased **0.4.5** line. Published adapter **0.4.4** does not list it. `dry_run` stays on `edit`. `confirm` true also needs `destructive` and `approval_skip`. Not tagged |
| Must | **Deprecation warnings.** In the tree. Marked v1 routes and tool fields warn. No removal date. `/api/v2` is not built. piherder-ha and piherder-mcp are not moved onto v2 |
| Must | **One job model for new destructive paths.** In the tree. A new destructive operation is a job: `pending`, `running`, `succeeded`, `failed`, `cancelled`. The caller gets a job id. Existing v1 calls stay synchronous, including `POST /api/v1/servers/{id}/docker/volumes` and hosted `prune_volumes` |

### Should

| Tier | Lock |
|------|------|
| Should | **Stricter command-audit redaction.** Cover more pasted secrets (sudo, `read -s`, arguments). The filter stays heuristic. The wiki keeps the warning that a transcript is not secret-free |
| Should | **Server-side approval.** In the tree for unused-volume prune. `POST /api/v1/servers/{id}/destructive-jobs` creates a pending job and does not delete. A person approves it on the Jobs page. `approval_skip` is off unless the owner ticks it. `destructive` does not include it. Immediate `confirm` needs both. The tag can ship if a later walk slips |
| Should | **Optional scheduler service.** A separate process holds the schedule with a Redis leader lock (one active). Web still runs as one process when the service is off. Hosted `/mcp` stays in web. This does not require a second web replica |

### Discover

| Tier | Lock |
|------|------|
| Discover | **SiteWatcher status.** Issue [#102](https://github.com/bjorngluck/piherder/issues/102). A read-only summary in the integration catalog, from a public status URL the operator saves. Show each site's last state and the overall availability. No write to that service. The tag can ship without it |
| Discover | **Fine-grained roles.** A v1.16 slice: owner, operator, viewer. A token cannot exceed the person who owns it. Not the 2.0 RBAC redesign, and not `/api/v2`. The tag can ship without it |

### Defer

These stay notes. They are not this train.

- Per-host Prometheus sensor ignore. Per-target scrape status.
- KI-console-samsung-keyboard. KI-console-mobile-soft-tab. The known-issue text stays.
- Per-project column profiles. `dns_then_start` (flip a name before the destination is up).
- `/api/v2`, MCP v2, and moving piherder-ha or piherder-mcp onto `/api/v2`.

### Off this ballot

| Topic | Lock |
|-------|------|
| v1.15.0 issues already in the tree | Stay off this train. They stay open on GitHub until asked |
| Removed 2026-10-27 | The list in [PLAN_v1.14.0.md](PLAN_v1.14.0.md) stays off future ballots |
| v1.15 operator track | Grafana contact point, scraping `/metrics`, node exporters, a tagged Tailscale key, and publishing the Drive OAuth app. Not repo work on this plan |
| Version bump | Package stays **1.15.0** until freeze |
| Demo | The public demo is not pointed at this branch |
| Pull request | Draft body is [PR_v1.16.0.md](PR_v1.16.0.md). Walks in [QA_v1.16.0.md](QA_v1.16.0.md) are not signed. Release notes, the `v*` tag, and the Hub push wait until asked |

### Build order

| # | Step | Tier |
|---|------|------|
| 1 | Destructive token scope ([#71](https://github.com/bjorngluck/piherder/issues/71)) | Must |
| 2 | Job model for new destructive paths | Must |
| 3 | Server-side approval | Should |
| 4 | Deprecation warnings | Must |
| 5 | Adapter cut: [#96](https://github.com/bjorngluck/piherder/issues/96) half and `prune_volumes` | Must |
| 6 | Command-audit redaction | Should |
| 7 | Optional scheduler service | Should |
| 8 | SiteWatcher ([#102](https://github.com/bjorngluck/piherder/issues/102)) and fine-grained roles, if capacity remains | Discover |

---

## 2. Capture log

| Date | What changed |
|------|----------------|
| 2026-12-06 | **Train opened** from shipped `main` at `2954209` after **v1.15.0**. Package stays `1.15.0`. Must: [#71](https://github.com/bjorngluck/piherder/issues/71), the [#96](https://github.com/bjorngluck/piherder/issues/96) adapter half, `prune_volumes` on the adapter, deprecation warnings, and a job model for new destructive paths. Should: command-audit redaction, server-side approval, optional scheduler service. Discover: [#102](https://github.com/bjorngluck/piherder/issues/102), fine-grained roles. Deferred: Prometheus sensor ignore, scrape status, both console known issues, column profiles, `dns_then_start`, and `/api/v2`. Nothing is built. No pull request. |
| 2026-12-06 | **Destructive scope.** [#71](https://github.com/bjorngluck/piherder/issues/71) is in the tree. `destructive` is off by default. A volume dry run stays on `edit`. `confirm` true also needs `destructive`. The 403 does not name volumes. The audit row records `scope`. Existing volume prune stays synchronous. The issue stays open. |
| 2026-12-06 | **Destructive jobs.** A new proposal is a job (`pending`, `running`, `succeeded`, `failed`, `cancelled`) and returns a job id. `POST /api/v1/servers/{id}/destructive-jobs` does not delete. A person approves it on the Jobs page. Immediate `confirm` also needs `approval_skip`, which is off unless the owner ticks it. Existing volume prune stays synchronous. |
| 2026-12-06 | **Deprecation warnings.** Unused-volume prune and build-cache prune stay synchronous and warn that 2.0 returns a job id. The `confirm` field on volume prune, Move, LAN Discovery scans, and device purge stays required and warns that 2.0 replaces it with a proposal. Responses send `Deprecation` and `X-PiHerder-Deprecation`. Hosted MCP marks the same fields. No removal date. `/api/v2` is not built. |
| 2026-12-06 | **Adapter cut.** On [piherder-mcp#10](https://github.com/bjorngluck/piherder-mcp/pull/10), package **0.4.5**. CI still installs from the lockfile, and Move, scan, and purge still send the caller's `confirm`. `prune_volumes` is added. `dry_run` true lists unused volumes. `confirm` true deletes them and the herder still requires `destructive` and `approval_skip`. Not tagged. |
| 2026-12-06 | **Command-audit redaction.** The next line after `read -s` or `sudo -S` is stored as `[redacted]`. Assignments, `--password` and `--token`, URL userinfo, `curl -u`, a password glued to `mysql -p` or `redis-cli -a`, and `echo secret \| sudo -S` are masked. The filter stays heuristic. The wiki still says a transcript is not secret-free. |
| 2026-12-06 | **Optional scheduler.** Profile `scheduler` runs `python -m app.scheduler_service`. Web keeps the schedule, and hosted `/mcp`, until `PIHERDER_SCHEDULER_EXTERNAL=true`. A Redis lock allows one holder. The scheduler process takes the lock from web. Web takes it back when that process stops. A second web replica is not required. |
| 2026-12-06 | **SiteWatcher status.** Issue [#102](https://github.com/bjorngluck/piherder/issues/102). Catalog → Integrations saves a public status page URL and GETs `{page}/data?days=1`. The page shows each site's last state and the one-day availability. No credentials and no write to that service. The issue stays open. |
| 2026-12-06 | **Role ceiling.** `owner` is another name for the admin role. Stored rows stay `admin`. A token cannot be wider than that person: an operator cannot hold `admin` or `approval_skip`, and a viewer stays on `read`. Demotion applies on the next call. Disabling the owner rejects the token. Deleting the owner revokes it. A token with no owner keeps its saved scopes. Not the 2.0 role rename. |
| 2026-12-07 | **Operator walk and example frames.** [QA_v1.16.0.md](QA_v1.16.0.md) is the walk. Boxes are open. Example frames for the token scopes, a volume-prune approval, and SiteWatcher are wired. Names are examples. Release notes are not written. Draft pull request body is [PR_v1.16.0.md](PR_v1.16.0.md). |
| 2026-12-07 | **Review on [#105](https://github.com/bjorngluck/piherder/pull/105).** Follow-ups below. Not built. |

---

## 3. Next

| # | Step | Status |
|---|------|--------|
| 1 | Open **`v1.16.0-dev`** on shipped `main` | **Done** 2026-12-06 |
| 2 | Record the vote | **Done** 2026-12-06. This file |
| 3 | Must, in build order | Destructive scope, the job model, deprecation warnings, and the adapter 0.4.5 line are in the tree. The adapter is not tagged |
| 4 | Should | Volume-prune approval, command-audit redaction, and the optional scheduler service are in the tree |
| 5 | Discover, if capacity remains | SiteWatcher status and the role ceiling are in the tree |
| 6 | Operator QA, release notes, version pull request | QA sheet written 2026-12-07. Walks not signed. Example frames wired. Release notes wait. Draft pull request is [#105](https://github.com/bjorngluck/piherder/pull/105). Review follow-ups are planned and not built |
| 7 | Review follow-ups on [#105](https://github.com/bjorngluck/piherder/pull/105) | Must: scheduler lock uses the v1.15 Redis URL. Should: one approval wins. Nice: proposals expire. See section 4 |
| 8 | Freeze, tag, Hub publish | Wait until asked. Package stays **1.15.0** |

---

## 4. Review follow-ups

From the review on [#105](https://github.com/bjorngluck/piherder/pull/105) (2026-12-07, head `b776cc1`). Not built.

**Must.** `scheduler_leader.redis_client()` reads `CELERY_BROKER_URL` or `REDIS_URL` on its own. Host locks use `effective_broker_url()` after `prepare_process_urls()` normalizes an empty password (`redis://:@host`) so Redis is not sent an empty AUTH. The scheduler healthcheck imports `scheduler_leader` and does not import `app.config`, so that normalize never runs. A failed claim pauses web when `PIHERDER_SCHEDULER_EXTERNAL` is on, and the schedule stops. Use the shared resolver inside `redis_client()`, including the normalize, so the healthcheck and the lead loop open the same URL. While the flag is on, a claim that stays failed for more than one lock TTL (20 seconds) logs a warning and increments the existing `redis_error` lock counter. The flag-off path still does not touch Redis.

**Should.** `approve()` in `app/services/destructive_jobs.py` checks `pending`, then writes `running`, then prunes inside the web request. Two clicks can both pass the check. One conditional update sets `running` only where `status` is still `pending`, and only a rowcount of 1 continues. The other request gets 409. Hold the v1.15 host lock (`backup` on that server) for the prune, and if the lock is busy set the job back to `pending` and return 409. Do not leave it `running`.

**Nice.** A pending `destructive_proposal` approved days later prunes whatever is unused then, not what the caller saw. The existing stale-data job already runs on a schedule. Extend that pass to set those pending rows to `cancelled` after 24 hours. Do not delete them. They are not terminal, so today's age delete does not touch them.

**Not this train.** Leader claim stays get-then-set. Web can fire for one 5 second tick after the scheduler takes the lock. One scheduler plus the host lock is enough here. The atomic claim is a line on [PLAN_v2.0.0.md](PLAN_v2.0.0.md). SiteWatcher may follow a redirect. That matches an admin-typed URL with no userinfo. No change unless a later security review asks for one.

---

*Opened 2026-12-06. Package stays 1.15.0. Must, Should, and both Discover items are in the tree. The adapter 0.4.5 line is not tagged. `/api/v2` waits for 2.0.*
