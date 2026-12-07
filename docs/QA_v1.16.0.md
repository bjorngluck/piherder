# PiHerder v1.16.0 (operator QA / sign-off)

**Branch:** `v1.16.0-dev`

**Code freeze:** not set. Package stays **`1.15.0`**. About and the footer stay **1.15.0**.

**Package:** **`1.15.0`**. Image tags `1.15.0`, `1.15`, and `latest` stay `sha256:078ff16f8fae36add935efb67dfa692a4e72d05542e95cd6d62f741d99a52e2a`. Pin `1.14.0` stays that release.

**Operator QA:** not signed. These boxes are the walk. Do not tick a box that was not tried on a rebuilt web and worker.

**Release notes:** not written. Do not tag or publish from this file.

**Screenshots:** example frames are wired in the [v1.16 pack](../wiki/assets/screenshots/README.md#v116--pack-status). Names and addresses are examples (`host-a`, `example.com`, `192.0.2.0/24`). The frames do not show the footer. They are rendered from the current templates. Confirm them on a rebuilt web before signing this section.

**Pull request:** body is [PR_v1.16.0.md](PR_v1.16.0.md). Draft until these gates are signed. Merge, the tag, and the Hub push are a separate ask.

This file is **maintainer-only** (repo `docs/`). It is **not** published on the operator wiki.

Plan: [PLAN_v1.16.0.md](PLAN_v1.16.0.md). v1.15 sign-off stays [QA_v1.15.0.md](QA_v1.15.0.md). Do not re-open those boxes.

Plugin work is [bjorngluck/piherder-ha](https://github.com/bjorngluck/piherder-ha). It is not inside the PiHerder image. Adapter work is [bjorngluck/piherder-mcp](https://github.com/bjorngluck/piherder-mcp). Do not point the public demo at this branch. Do not photograph the public demo. Mask names, paths, addresses, and secrets.

Rebuild **web** and **celery-worker** from this branch before the UI and job walks. The running image does not include this branch until then.

---

## Destructive token scope (Must)

Issue [#71](https://github.com/bjorngluck/piherder/issues/71). Design is [71-token-scopes.md](design/71-token-scopes.md). The issue stays open until the release.

- [ ] Settings → API management shows `destructive` and `approval_skip`. Both start unticked. `edit` does not tick them
- [ ] A volume dry run with `edit` lists dangling volumes and deletes nothing. It writes no audit row
- [ ] `confirm` true without `destructive` is HTTP 403 and does not name the volumes
- [ ] `confirm` true with `destructive` and without `approval_skip` is HTTP 403 and does not delete
- [ ] `confirm` true with both scopes deletes unused volumes and writes audit `docker_volume_prune` with `scope`, `source`, the deleted names, and `bytes_reclaimed`
- [ ] An existing `edit` token does not gain `destructive` or `approval_skip`

## Job model and approval (Must, Should)

Existing volume prune stays synchronous. A new proposal is the job.

- [ ] `POST /api/v1/servers/{id}/destructive-jobs` with `action` `volume_prune` returns a job id and does not delete
- [ ] The Jobs page shows that row as **Volume prune approval**, status `pending`, with **Approve** and **Cancel**
- [ ] **Approve** runs the delete and the row leaves `pending`. **Cancel** does not delete
- [ ] The same proposal key returns the existing job instead of a second row
- [ ] The host Docker page volume confirm still queues `docker_prune`. It is not this approval row

## Deprecation warnings (Must)

No removal date. `/api/v2` is not built. The calls still succeed.

- [ ] Unused-volume prune and build-cache prune send `Deprecation` and `X-PiHerder-Deprecation`. The body is still the synchronous result
- [ ] Move, a LAN Discovery scan, a device scan, and both purge calls send the `confirm` notice. `confirm` is still required
- [ ] Hosted `prune_volumes`, `prune_build_cache`, `start_move`, `start_discovery`, and the purge and device-scan tools carry the same notices
- [ ] A route that 2.0 does not change does not send those headers

## Adapter (Must)

Not herder code. [piherder-mcp#10](https://github.com/bjorngluck/piherder-mcp/pull/10) is package **0.4.5**. It is not merged and not tagged. Published adapter **0.4.4** does not list `prune_volumes`.

- [ ] That pull request installs CI from the lockfile. Move, scan, and purge send the caller's `confirm`
- [ ] `prune_volumes` with `dry_run` true lists dangling volumes and does not delete
- [ ] `prune_volumes` with `confirm` true is refused by this herder unless the token has `destructive` and `approval_skip`
- [ ] `uvx piherder-mcp` still installs **0.4.4**

## Command-audit redaction (Should)

The filter stays heuristic. A transcript is not secret-free.

- [ ] The next line after `read -s` or `sudo -S` is stored as `[redacted]`
- [ ] An assignment, `--password`, `--token`, URL userinfo, `curl -u`, a password glued to `mysql -p` or `redis-cli -a`, and `echo secret | sudo -S` are masked in the stored transcript
- [ ] A normal command that is not one of those patterns is stored as typed

## Optional scheduler (Should)

Off by default. Web keeps the schedule until the flag is on.

- [ ] With `PIHERDER_SCHEDULER_EXTERNAL` unset, web still runs the schedule and About lists it
- [ ] With the flag on and profile `scheduler` up, the scheduler process holds the Redis lock and web does not also fire those jobs
- [ ] Stopping the scheduler process lets web take the schedule back
- [ ] Hosted `/mcp` still answers on web while the flag is on

## SiteWatcher (Discover)

Issue [#102](https://github.com/bjorngluck/piherder/issues/102). The issue stays open until the release.

- [ ] Catalog → Integrations → **+ SiteWatcher** saves a public page URL. **Test only** reads `{page}/data?days=1` and does not save
- [ ] The detail page shows one-day availability and each site's last state (`available`, `unavailable`, `paused`, `no recent data`)
- [ ] The integration stores no credential. PiHerder does not create, pause, or delete sites on that service
- [ ] A failed poll keeps the previous summary and shows the error
- [ ] A page that is not reachable from the web container fails the test and does not pretend the sites are up

## Role ceiling (Discover)

`owner` is another name for the admin role. Stored rows stay `admin`.

- [ ] An operator cannot save a token with `admin` or `approval_skip`. `destructive` is allowed
- [ ] A viewer token stays on `read` (and `feature:*` if set). It cannot hold `jobs`, `edit`, `files`, or `destructive`
- [ ] Demoting the owner drops the extra scopes on the next API call. The saved list is not rewritten
- [ ] A disabled owner makes that token fail with HTTP 401
- [ ] Deleting the owner revokes the token
- [ ] A token with no owner keeps the scopes that were saved

## Screenshots

Example frames, wired 2026-12-07. Names and addresses are examples. The v1.15 pack stays. Do not retake it. Do not photograph the public demo.

- [x] `settings-api-scopes.png`
- [x] `jobs-volume-approval.png`
- [x] `integrations-sitewatcher.png`
- [ ] A rebuilt web matches these three frames

## 1.15 regression

Do not retick [QA_v1.15.0.md](QA_v1.15.0.md).

- [ ] Login still shows **Action needed** when the default database password is set and demo mode is off. The notice has no dismiss control
- [ ] A quiet host still opens one `host_unreachable` alert, and unchecking **Raise this alert** clears it
- [ ] Volume prune on the API still needs `confirm` true
- [ ] `GET /ready` still checks the database, Redis, and the migration head, and the body has no URL

## Later

Not a walk on this train.

- Prometheus sensor ignore, scrape status, both console known issues, column profiles, `dns_then_start`, and `/api/v2`
- Release notes, code freeze, the package bump to **1.16.0**, the tag, and the Hub publish
- Closing [#71](https://github.com/bjorngluck/piherder/issues/71), [#96](https://github.com/bjorngluck/piherder/issues/96), and [#102](https://github.com/bjorngluck/piherder/issues/102). Those stay open until asked

borg, kopia, rclone crypt, and putting the Home Assistant plugin in the image stay off this train. The removed set from 2026-10-27 stays off future ballots. The list is in [PLAN_v1.14.0.md](PLAN_v1.14.0.md).
