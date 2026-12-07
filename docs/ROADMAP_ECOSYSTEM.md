# PiHerder ecosystem roadmap

**Status:** Active  
**Date:** 2026-07-12 · **Refreshed:** 2026-12-07 ([v1.15.0](RELEASE_v1.15.0.md) is shipped. Package **1.15.0**. Pin `1.14.0` stays that release. [v2.0.0](PLAN_v2.0.0.md) is a draft.)
**Related:** [SPEC.md](../SPEC.md) · [ADMIN.md](ADMIN.md) · [PLAN_v1.2.0.md](PLAN_v1.2.0.md) · [PLAN_v1.3.0.md](PLAN_v1.3.0.md) · [PLAN_v1.4.0.md](PLAN_v1.4.0.md) · [PLAN_v1.5.0.md](PLAN_v1.5.0.md) · [PLAN_v1.6.0.md](PLAN_v1.6.0.md) · [PLAN_v1.7.0.md](PLAN_v1.7.0.md) · [PLAN_v1.8.0.md](PLAN_v1.8.0.md) · [PLAN_v1.9.0.md](PLAN_v1.9.0.md) · [PLAN_v1.10.0.md](PLAN_v1.10.0.md) · [PLAN_v1.11.0.md](PLAN_v1.11.0.md) · [PLAN_v1.12.0.md](PLAN_v1.12.0.md) · [PLAN_v1.13.0.md](PLAN_v1.13.0.md) · [PLAN_v1.14.0.md](PLAN_v1.14.0.md) · [DECISION_MCP_SVC.md](DECISION_MCP_SVC.md) · [FEATURE_PLAN_SERVICE_MIGRATION.md](FEATURE_PLAN_SERVICE_MIGRATION.md) · [RELEASE_v1.1.1.md](RELEASE_v1.1.1.md) · [RELEASE_v1.1.0.md](RELEASE_v1.1.0.md) · [PLAN_v1.1.0.md](PLAN_v1.1.0.md) · [RELEASE_v1.0.0.md](RELEASE_v1.0.0.md) · [PLAN_v1.0.0.md](PLAN_v1.0.0.md) · [FEATURE_PLAN_HOME_ASSISTANT.md](FEATURE_PLAN_HOME_ASSISTANT.md) · [FEATURE_PLAN_PIHOLE_NPM_CERTS.md](FEATURE_PLAN_PIHOLE_NPM_CERTS.md) · [FEATURE_PLAN_LAN_NMAP.md](FEATURE_PLAN_LAN_NMAP.md)
**License:** MIT open source (see [LICENSE](../LICENSE)).

This document is the public multi-horizon roadmap for taking PiHerder from a production-ready **fleet manager** to the hub of a self-hosted **homelab / security ops** ecosystem (DNS, proxy, monitoring, smart home, media, automation).

Design principles stay the same as SPEC:

- Auditable privileged actions  
- Secrets encrypted at rest; decrypt only in memory for jobs  
- Offline / air-gapped ready once built  
- Dangerous or external actions are **opt-in** (preview → confirm → audit)  
- Integrations are **optional** — core fleet ops work alone  

---

## Release track

| Version | Theme | Horizon | Status |
|---------|--------|---------|--------|
| **v0.2.0** | Production install story (compose, token REST, prod docs) + H0.5 + early Kuma | H0 / H0.5 | **Tagged** 2026-07-10, [RELEASE_v0.2.0.md](archive/v0/RELEASE_v0.2.0.md) |
| **v0.2.x** | Platform reliability (host deps, stack Status tab, multi-worker) | H0.5 | Shipped on main (included in v0.2.0) |
| **v0.3.0** | Integration hub, Kuma + **Grafana** (kinds, templates, Docker chips) | H1 | **Tagged** 2026-07-11, [RELEASE_v0.3.0.md](archive/v0/RELEASE_v0.3.0.md) |
| **v0.4.0** | Post-0.3 quality + **service templates** foundation (wizard, volumes/booleans, from-host, step-up secrets, wait modal, OOTB pack, desired state V1) | H2 + fixes | **Tagged** 2026-07-12, [RELEASE_v0.4.0.md](archive/v0/RELEASE_v0.4.0.md) · [PLAN_v0.4.0.md](archive/v0/PLAN_v0.4.0.md) · [FEATURE_PLAN_TEMPLATES.md](FEATURE_PLAN_TEMPLATES.md) |
| **v0.4.x** | *(folded)* Former ops track — drift, NPM connector, git catalog, `.env` migrate | H1/H2 | **Absorbed into v0.5.0** (no separate planning phase) |
| **v0.5.0** | **First RC**, ops depth + template polish + restore + DNS fabric + Pi-hole/NPM/certs + production wikis + multi-arch + freeze bar | RC | **Tagged** 2026-07-17, [RELEASE_v0.5.0.md](archive/v0/RELEASE_v0.5.0.md) · [PLAN_v0.5.0.md](archive/v0/PLAN_v0.5.0.md) |
| **v0.6.0** | **RC2 polish**, template Jobs, cert UX (edge map, presets), Docker bulk, topology+coverage; wizard **out** | H2.75 P1 + H2.5 stretch + polish | **Tagged** 2026-07-18, [RELEASE_v0.6.0.md](archive/v0/RELEASE_v0.6.0.md) · [PLAN_v0.6.0.md](archive/v0/PLAN_v0.6.0.md) |
| **v0.7.0** | **Add-host wizard** + **Playwright E2E** + topology annotations + **compose sets** + drift Job | H2.75 P2 + quality | **Tagged** 2026-07-19, [RELEASE_v0.7.0.md](archive/v0/RELEASE_v0.7.0.md) · [PLAN_v0.7.0.md](archive/v0/PLAN_v0.7.0.md) |
| **v0.8.0** | **RC3**, overall polish · extend E2E + **~50% coverage** · **full docs review + screenshots** · **LAN nmap** (auto-create + network view) · brand refresh | Quality + H2.5 H1 | **Tagged** 2026-07-22, [RELEASE_v0.8.0.md](archive/v0/RELEASE_v0.8.0.md) · [PLAN_v0.8.0.md](archive/v0/PLAN_v0.8.0.md) · [FEATURE_PLAN_LAN_NMAP.md](FEATURE_PLAN_LAN_NMAP.md) · wiki [lan-discovery](../wiki/integrations/lan-discovery.md) |
| **v0.9.0** | **Last pre-production**, UX/UI consistency · unit **55%+** · E2E on touched surfaces · **HAOS path 1** (SSH / `ha` CLI) | Quality + H3 discovery | **Tagged** 2026-07-26, [RELEASE_v0.9.0.md](archive/v0/RELEASE_v0.9.0.md) · [PLAN_v0.9.0.md](archive/v0/PLAN_v0.9.0.md) · [FEATURE_PLAN_HOME_ASSISTANT.md](FEATURE_PLAN_HOME_ASSISTANT.md) |
| **v0.8.x / later** | Host stats/commands, bootstrap depth, web SSH; topology column profiles | H2.75 P3–P5 + residual | After RC3 as capacity |
| **v1.0.0** | **First production** — security · authz · validation · credential recovery · known-issue burn-down · docs | Production bar | **Tagged** 2026-07-28 — [RELEASE_v1.0.0.md](RELEASE_v1.0.0.md) · [PLAN_v1.0.0.md](PLAN_v1.0.0.md) · Hub `1.0.0` / `1.0` / `latest` |
| **v1.0.x** | Production patches (security / critical) | Patch | As needed |
| **v1.1.0** | **Day-to-day operator improvements** — certs · discovery · identity · operator UX · topology/maps · integrations/API | Post-1.0 minor | **Tagged** 2026-08-08 — [RELEASE_v1.1.0.md](RELEASE_v1.1.0.md) · [PLAN_v1.1.0.md](PLAN_v1.1.0.md) · Hub `1.1.0` / `1.1` / `latest` |
| **v1.1.x** | Production patches | Patch | Prefer upgrade to **v1.3.x** |
| **v1.2.0** | **Big train** — WebAuthn · SSO/OIDC · webshell · gated demo · backup retry · full DB DR · security remediations | Post-1.1 minor | **Tagged** — prior — [RELEASE_v1.2.0.md](RELEASE_v1.2.0.md) · [PLAN_v1.2.0.md](PLAN_v1.2.0.md) |
| **v1.2.x** | Production patches | Patch | Prefer upgrade to **v1.3.x** |
| **v1.3.0** | **Operator policy + scale UX** — password/2FA/step-up · multi-identity console · opt-in command audit · console knobs · map/alert severity · pagination & search · **insights (N reports)** · **host files (F manager)** · **AC-fg** Cap · ACME (consideration) | Post-1.2 minor | **Tagged** 2026-08-22 — [RELEASE_v1.3.0.md](RELEASE_v1.3.0.md) · [PLAN_v1.3.0.md](PLAN_v1.3.0.md) · [QA_v1.3.0.md](QA_v1.3.0.md) · Hub `1.3.0` / `1.3` / `latest` |
| **v1.4.0** | **Service migration** — move a compose project host→host (stop, dataset copy, CNAME **or NPM backend** retarget, both Pi-hole `restartdns`, dest start, TLS/Kuma validate, leftover) + **host lock** (HAOS refuse, Frigate/TPU-class) + demo simulated Files | Post-1.3 minor | **Tagged** 2026-09-06 — [RELEASE_v1.4.0.md](RELEASE_v1.4.0.md) · [PLAN_v1.4.0.md](PLAN_v1.4.0.md) · wiki [Move a service](../wiki/docker/service-migration.md) · Hub `1.4.0` / `1.4` / `latest` |
| **v1.5.0** | **Job runtime** — Move on **Celery worker** + Reports pin/hide/reorder + Move jobs card + unit **≥ 70%**. Kill switch stays **false**. | Post-1.4 minor | **Tagged** 2026-09-18 — [RELEASE_v1.5.0.md](RELEASE_v1.5.0.md) · [PLAN_v1.5.0.md](PLAN_v1.5.0.md) · [QA_v1.5.0.md](QA_v1.5.0.md) · Hub `1.5.0` / `1.5` / `latest` |
| **v1.6.0** | **HACS on HA + console mux** — Slice 1 + Slice 1b (plugin **0.2.4**) · Mux-1 · CSP script nonces · fail-path Move undo · unit fail-under **75**. Move stays off. | Post-1.5 minor | **Tagged** 2026-09-25 — [RELEASE_v1.6.0.md](RELEASE_v1.6.0.md) · [PLAN_v1.6.0.md](PLAN_v1.6.0.md) · Hub `1.6.0` / `1.6` / `latest` |
| **v1.7.0** | **Token-API MCP, then one job runtime** — **MCP-1** · **Jr-1** · **Brand-1/2** · **Jr-2** · **HA-cards** (plugin **0.3.0**). Fail-under **80**. | Post-1.6 minor | **Tagged** 2026-09-28 — [RELEASE_v1.7.0.md](RELEASE_v1.7.0.md) · [PLAN_v1.7.0.md](PLAN_v1.7.0.md) · Hub `1.7.0` / `1.7` / `latest` |
| **v1.8.0** | **MCP job types, then backup destinations, then HA cards** — **MCP-jobs** widens `trigger_job` to the existing jobs POST. **Bak-alt** discovery is Must. The Google Drive copy, **Mux-2**, **Undo-2**, and **Jr-web** shipped (a Drive copy may run for 7 days). OneDrive and LAN NAS/SMB are listed and not selectable. Plugin **0.4.4** is the card (walk and pictures on **0.4.3**): host strip, history click, and start, stop, restart, or update of one compose service. One-service jobs stay off MCP adapter **0.2.0**. AC-fg stays parked. Move, Files, and whole-project stop stay out. | Post-1.7 minor | **Shipped** 2026-10-01. Tag **v1.8.0**. Hub `1.8.0` / `1.8` / `latest`. [PLAN_v1.8.0.md](PLAN_v1.8.0.md) · [RELEASE_v1.8.0.md](RELEASE_v1.8.0.md) |
| **v1.9.0** | **One-service MCP, a LAN share, then Move on by default** — **MCP-svc** (published adapter **0.3.1**), selectable **LAN NAS / SMB** beside Drive, **Move default-on** (UI, HA card, `POST /moves`), **Remove** one backup dest (#25), **HA Slice 3** plugin **0.5.0** (poll-only), **CSP Slice 2**. **OneDrive** stays unselectable on this tag. | Post-1.8 minor | **Shipped** 2026-10-02. Tag **v1.9.0**. Package **1.9.0**. Hub `1.9.0` / `1.9` / `latest`. [PLAN_v1.9.0.md](PLAN_v1.9.0.md) · [RELEASE_v1.9.0.md](RELEASE_v1.9.0.md) · [QA_v1.9.0.md](QA_v1.9.0.md) |
| **v1.10.0** | **NAS copy, OneDrive, then agent sign-in** — Must: **Copy now** on a dedicated NAS, selectable **OneDrive**, **MCP OAuth**, copy the herder self-backup, `dependabot.yml`, and close the matching Dependabot alerts. Should: **N3c** first slice, demo on the latest image, sibling-repo Dependabot. Template fleet overview is on the template page. Path C is discovered and not built. | Post-1.9 minor | **Released** 2026-10-05. Tag **v1.10.0**. Package **1.10.0**. Hub `1.10.0` / `1.10` / `latest`. [PLAN_v1.10.0.md](PLAN_v1.10.0.md) · [RELEASE_v1.10.0.md](RELEASE_v1.10.0.md) · [QA_v1.10.0.md](QA_v1.10.0.md) |
| **v1.11.0** | **A passkey counts as 2FA, then a host copies straight out** — Must: passkey versus Force 2FA, Path C decision, Path C build. Should: MCP Move, MCP nmap, and discovery devices, landed. Adapter **[0.4.2](https://github.com/bjorngluck/piherder-mcp/releases/tag/v0.4.2)** is on PyPI. Git-rich onboard landed. NPM CRUD and remote restore moved to v1.12. Package **1.11.0**. | Post-1.10 minor | **Released** 2026-10-18. Tag **v1.11.0**. Image `1.11.0` / `1.11` / `latest`. Operator walks signed. [PLAN_v1.11.0.md](PLAN_v1.11.0.md) · [RELEASE_v1.11.0.md](RELEASE_v1.11.0.md) · [QA_v1.11.0.md](QA_v1.11.0.md) |
| **v1.12.0** | **Quieter lists, then honest backup and image signals.** Must is in: read audit, host-facts lists, critical backup-credential alert, self-backup last success, admin alert, image update flag ([#47](https://github.com/bjorngluck/piherder/issues/47)), OS end of life ([#49](https://github.com/bjorngluck/piherder/issues/49)), the update-check gap, and git checkout ownership. Direct copy on a different CPU is in. Missed scheduled run is in. Copy before the backups is in. Backup time is on `list_servers` and `get_server`. Docker prune is a job. The GitHub adapter readme badges herder v1.12.0. About opens scheduled jobs by type, with each host's last run and next fire. An OS patch job keeps apt's error output, including when sudo drops DEBIAN_FRONTEND. The history sweep is in on this tree. The push denylist checks added lines when its secret is set. The three lockfiles pin Mako 1.4.3 and multidict 6.9.1. Actions stay on major tags. Open Dependabot alerts on main clear when this branch lands. This branch pins aiohttp 3.14.4, yarl 1.25.1, Mako 1.4.3, and multidict 6.9.1. Adapter **0.4.3** is on PyPI and includes that readme. Remote restore, a direct hop that does not wait on a stuck folder row, NPM proxy create/edit/delete, and a read-only admin API are in. Draft notes: [RELEASE_v1.12.0.md](RELEASE_v1.12.0.md). The history sweep is in on this tree. The push denylist checks added lines when its secret is set. The three lockfiles pin Mako 1.4.3 and multidict 6.9.1. Actions stay on major tags. Open Dependabot alerts on main clear when this branch lands. This branch pins aiohttp 3.14.4, yarl 1.25.1, Mako 1.4.3, and multidict 6.9.1. Remote restore, the direct hop, NPM proxy create/edit/delete, and the read-only admin API are in. Docker prune ([#48](https://github.com/bjorngluck/piherder/issues/48)) is in. Package **1.12.0**. | Post-1.11 minor | **Released** 2026-10-22. Tag **v1.12.0**. Image `1.12.0` / `1.12` / `latest`. Pin `1.11.0` / `1.11` stays the previous image. **Open** 2026-10-18 on `v1.12.0-dev`. Must is in. Direct copy on a different CPU is in. Missed scheduled run is in. Copy before the backups is in. Backup time is on `list_servers` and `get_server`. Docker prune is a job. Remote restore, the direct hop, NPM CRUD, and the read-only admin API are in. Notes are [RELEASE_v1.12.0.md](RELEASE_v1.12.0.md). [PLAN_v1.12.0.md](PLAN_v1.12.0.md) · [QA_v1.12.0.md](QA_v1.12.0.md) |
| **v1.13.0** | **Ownership on restore, and a hint when a MAC changes.** Must and Should are on `v1.13.0-dev`: restore ownership sidecar, possible NIC change and Replace stale MAC ([#50](https://github.com/bjorngluck/piherder/issues/50)), token secret off the query string, docs pins, host tool bootstrap and feature preflight (`POST /servers/{id}/host-deps/bootstrap`, audit `host_bootstrap`), backup minutes across all 1,440 slots, Docker build cache and buildx cache, per-host `docker_prune` (volumes off), dangling images after a successful update, a 30 minute inventory refresh reset, stuck-queue alert and gauges, read-only alerts, OAuth token name suffix, orphaned running jobs, and `get_engine()`. Published adapter stays **0.4.3**. Package **1.13.0**. Tagged **v1.13.0**. | After v1.12.1 | **Released** 2026-10-26. Tag **v1.13.0**. Package **1.13.0**. [PLAN_v1.13.0.md](PLAN_v1.13.0.md) · [RELEASE_v1.13.0.md](RELEASE_v1.13.0.md) · [QA_v1.13.0.md](QA_v1.13.0.md) |
| **v1.14.0** | **Catch up a missed slot, warn on Drive OAuth, summarise the fleet, and fix the mobile console.** Must is in the tree: [#62](https://github.com/bjorngluck/piherder/issues/62), [#63](https://github.com/bjorngluck/piherder/issues/63), [#61](https://github.com/bjorngluck/piherder/issues/61), the mobile console, coverage fail-under **85**, [piherder-ha#6](https://github.com/bjorngluck/piherder-ha/issues/6), and adapter **0.4.4**. Should in the tree: [#64](https://github.com/bjorngluck/piherder/issues/64), HACS install wording, a pre-restore snapshot, manifest file and byte checks, a dry-run restore preview, the compose git drift badge, and volume prune on the API and hosted `/mcp`. Adapter **0.4.4** does not list volume prune. The push-denylist workflow is in. Secret `PIHERDER_PUSH_DENYLIST` is set. Actions run 215 printed `push denylist clean`. [#50](https://github.com/bjorngluck/piherder/issues/50) shipped in v1.13.0 and is not rebuilt. Package **1.14.0**. Pin `1.13.0` stays that release. Notes: [RELEASE_v1.14.0.md](RELEASE_v1.14.0.md). QA signed 2026-11-08. | After v1.13.0 | **Released** 2026-11-08. Tag **v1.14.0**. [PLAN_v1.14.0.md](PLAN_v1.14.0.md) · [RELEASE_v1.14.0.md](RELEASE_v1.14.0.md) · [QA_v1.14.0.md](QA_v1.14.0.md) |
| **v1.15.0** | **Hardening.** Boot stays up when a database or Redis secret is weak and shows a notice on every page. A host alerts as unreachable only after it stops answering. `GET /ready` checks the database, Redis, and migration head. CI coverage fail-under is **90**. [#71](https://github.com/bjorngluck/piherder/issues/71) is design only. Package **1.15.0**. Image tags `1.15.0`, `1.15`, and `latest` are `sha256:078ff16f8fae36add935efb67dfa692a4e72d05542e95cd6d62f741d99a52e2a`. Pin `1.14.0` stays that release. Plugin **0.5.4** and adapter **0.4.4** stay. | After v1.14.0 | **Released** 2026-12-06. Tag **v1.15.0**. [RELEASE_v1.15.0.md](RELEASE_v1.15.0.md). [PLAN_v1.15.0.md](PLAN_v1.15.0.md) · [QA_v1.15.0.md](QA_v1.15.0.md) |
| **v2.0.0** | **Draft.** Control plane split, one job model, server-side approval, RBAC, `/api/v2`, Postgres-only, self-backup, themes. Post-quantum: hybrid SSH and TLS key agreement, then AES-256-GCM for secrets stored in the database. Hybrid with fallback. In-place upgrade keeps the master key, fleet keys, and TLS certificate. Fernet rows stay readable until a backup and a resumable rewrite. | After the last 1.x | **Draft.** [PLAN_v2.0.0.md](PLAN_v2.0.0.md). Not an open train. |

**Decision:** All fixes after `v0.3.0` shipped in **`v0.4.0`** (no intermediate `v0.3.1`). Historical bug list: [PLAN_v0.4.0.md](archive/v0/PLAN_v0.4.0.md) §2.

**Decision (2026-07-12):** **Single development target `v0.5.0`** — former “v0.4.x ops” and “RC polish” are one cycle. Optional intermediate git tags only if something must ship early.

**Decision (2026-07-17):** **Single development target `v0.6.0` (RC2)**, operator polish + selected H2.75 slices. See [PLAN_v0.6.0.md](archive/v0/PLAN_v0.6.0.md).

**Decision (2026-07-18):** Runtime topology stream (**H2**) + Kuma coverage (**H3**) **closed for 0.6**. **LAN discovery / nmap (H1)** scheduled for **v0.8.0 RC3** (not 0.6). Topology residual (configurable columns / link-to-column) is post-0.6 polish → RC3 capacity.

**Decision (2026-07-18 freeze):** **v0.6.0 product code frozen**. **Add-host wizard (H2.75 P2)** and **wiki screenshot refresh** deferred to **v0.7.0**. Onboarding for 0.6 remains form + SSH access panel.

**Decision (2026-07-18):** **Single development target `v0.7.0`**, add-host wizard + screenshot pack + **Playwright E2E** (hard tag gate; separate CI job on main/PR); residual polish only as capacity. See [PLAN_v0.7.0.md](archive/v0/PLAN_v0.7.0.md).

**Decision (2026-07-19):** **v0.7.0 feature-locked and tagged**. Wizard, E2E A+B, annotations, compose sets, drift Job shipped. Screenshot pack deferred; residual polish + E2E/coverage growth + full docs review + **nmap** → **v0.8.0 RC3**. See [PLAN_v0.8.0.md](archive/v0/PLAN_v0.8.0.md) · [RELEASE_v0.7.0.md](archive/v0/RELEASE_v0.7.0.md).

**Production path:** ~~RC line through v0.9.0~~ → **v1.0.0** → **v1.1.0** → **v1.2.0 tagged** ([RELEASE_v1.2.0.md](RELEASE_v1.2.0.md)) → **v1.3.0 tagged** ([RELEASE_v1.3.0.md](RELEASE_v1.3.0.md)) → **v1.4.0 tagged** ([RELEASE_v1.4.0.md](RELEASE_v1.4.0.md) · [PLAN_v1.4.0.md](PLAN_v1.4.0.md)) → **v1.5.0 tagged** ([RELEASE_v1.5.0.md](RELEASE_v1.5.0.md)) → **v1.6.0 tagged** ([RELEASE_v1.6.0.md](RELEASE_v1.6.0.md) · [PLAN_v1.6.0.md](PLAN_v1.6.0.md)) → **v1.7.0 tagged** ([RELEASE_v1.7.0.md](RELEASE_v1.7.0.md)) → **v1.8.0 tagged** ([RELEASE_v1.8.0.md](RELEASE_v1.8.0.md) · [PLAN_v1.8.0.md](PLAN_v1.8.0.md)) → **v1.9.0 tagged** ([RELEASE_v1.9.0.md](RELEASE_v1.9.0.md) · [PLAN_v1.9.0.md](PLAN_v1.9.0.md)) → **v1.10.0 tagged** ([RELEASE_v1.10.0.md](RELEASE_v1.10.0.md) · [PLAN_v1.10.0.md](PLAN_v1.10.0.md)) → **v1.11.0 released** ([RELEASE_v1.11.0.md](RELEASE_v1.11.0.md) · [PLAN_v1.11.0.md](PLAN_v1.11.0.md)) → **v1.12.0 released** ([RELEASE_v1.12.0.md](RELEASE_v1.12.0.md) · [PLAN_v1.12.0.md](PLAN_v1.12.0.md)) → **v1.13.0 released** ([RELEASE_v1.13.0.md](RELEASE_v1.13.0.md) · [PLAN_v1.13.0.md](PLAN_v1.13.0.md)). **v1.14.0 released** ([RELEASE_v1.14.0.md](RELEASE_v1.14.0.md) · [PLAN_v1.14.0.md](PLAN_v1.14.0.md)). **v1.15.0 released** ([RELEASE_v1.15.0.md](RELEASE_v1.15.0.md) · [PLAN_v1.15.0.md](PLAN_v1.15.0.md)). Package **1.15.0**. Pin `1.14.0` stays that release.

**Decision (2026-07-22):** Post-0.8 operator UX triage, micro-pass **B1/E4/E8** on main for 0.8 screenshots; remaining discovery/Network/coverage polish → **v0.9.0** ([PLAN_v0.9.0.md](archive/v0/PLAN_v0.9.0.md)). Cross-cutting human-readable schedules, selectable hero stats, and full templates catalog redesign stay **post-1.0 discovery** (see Quality & platform § below).

**Decision (2026-07-22):** **v0.8.0 feature-locked and tagged**. LAN Discovery, screenshot pack, stale cleanup, coverage bar, brand refresh shipped. Next development is **v0.9.0**. See [RELEASE_v0.8.0.md](archive/v0/RELEASE_v0.8.0.md).

**Decision (2026-07-23):** **v0.9.0 locked as last pre-production** — UX/UI consistency (streams D/N/K/U), unit freeze **≥55%** with stepped CI fail-under, E2E basic coverage for every surface touched, and **Home Assistant discovery** ([FEATURE_PLAN_HOME_ASSISTANT.md](FEATURE_PLAN_HOME_ASSISTANT.md): path 1 mark/SSH in 0.9 capacity; path 1 REST lean **v1.0**; path 2 HAOS component **≥1.0**).

**Decision (2026-07-26):** Operator QA triage (letters A–AB). **Bugs A–E fixed on 0.9 train** (nmap confirm modal, hide version when anonymous, Path map NPM multi-path focus, Docker logs All services, backup-codes step-up 2FA). **v1.0** plan opened for production hardening + known issues O/R/T/U/V/W/X + auth redirect F + security AA; cert wizard **P** discovery in 1.0 / full **v1.1**. Post-1.0 backlog (historical): G password reset, H email, J favourites, K cross-host jump, L quick-editor scope note, M template fleet overview, N insights, Q git onboard, S discovery hygiene, Y API polish, Z SSO/OIDC, AB trusted-device detail. See [PLAN_v1.0.0.md](PLAN_v1.0.0.md).

**Decision (2026-07-26):** **v0.9.0 feature-locked and tagged**, last pre-production. HAOS path 1, dense UX, unit ≥55%, operator QA A to E. See [RELEASE_v0.9.0.md](archive/v0/RELEASE_v0.9.0.md).

**Decision (2026-07-28):** **v1.0.0 production train official / active.** Single development target; ship confidence over new surface; phases Sec → known-issues → DNS → cert discovery → docs freeze. Image tags at freeze: `1.0.0` / `1.0` / `latest`. See [PLAN_v1.0.0.md](PLAN_v1.0.0.md).

**Decision (2026-07-28):** **v1.0 production hardening continues with AC + AV** before tag — **AC** authorization matrix (route × role × API scopes, fix gaps, tests); **AV** risk-based input validation at dangerous sinks (paths, actions, cron, sizes). Explicitly **not** 1.0: full Form→Pydantic rewrite, multi-tenant/per-host ACLs, SSO. See [PLAN_v1.0.0.md](PLAN_v1.0.0.md) Phase E.

**Decision (2026-07-29):** **v1.1.0 train opened** on **`v1.1.0-dev`**. **Elevate production** on streams **A** certs · **B** discovery · **C** identity · **D** operator UX · **G** topology/maps · **I** integrations/API. Mode: focus · polish · discover · pull-in · defer. Enhanced themes → **v1.2 / v1.3 paths**. `main` stays patchable for **v1.0.x**. See [PLAN_v1.1.0.md](PLAN_v1.1.0.md).

**Decision (2026-07-29):** **ACME-in-herder (P-acme)** is a **desired** direction, **under consideration from v1.3+** — not v1.1. Do not replace NPM; deepen pull/renew when NPM is present. Challenge model open: human-assisted DNS/HTTP tokens vs automated DNS APIs vs hybrid. Prefer Certbot/lego *patterns* over forking NPM. Detail: [PLAN_v1.1.0.md](PLAN_v1.1.0.md) §6.1.

**Decision (2026-07-29 mid-train):** On `v1.1.0-dev`, elevation streams **landed**: **A** cert deploy-target wizard + verify · **B** discovery S1–S4 · **C** PP+AB + Cap (**AB-polish**, **H-lite** SMTP, **G1-lite** email reset) · **D** human schedules + ★ pins + host jump · **G** ports + cross-host edges · **I** **Y** API try/ReDoc + **Int-gen** generic links · **Wh-lite** Settings Alerts webhook. Residual: A1.6/A1.7 polish, operator QA, freeze. **WebAuthn/passkeys → v1.2**. See [PLAN_v1.1.0.md](PLAN_v1.1.0.md).

**Decision (2026-08):** **v1.2 re-scoped as big train** — WebAuthn + SSO/OIDC + webshell + **Cloudflare Access–gated demo** (VPS, `DEMO_MODE`, shared demo admin, no real onboard, API docs view-only). Not a live mirror of production. Detail: [PLAN_v1.2.0.md](PLAN_v1.2.0.md).

**Decision (2026-08-08):** **v1.2.0 train opened** on **`v1.2.0-dev`**. Streams **I** WebAuthn · **S** SSO/OIDC · **W** webshell · **D** demo platform · **B-retry** · **Q** quality. `main` stays patchable for **v1.1.x**. Package version stays `1.1.0` until freeze. See [PLAN_v1.2.0.md](PLAN_v1.2.0.md).

**Decision (2026-08-08):** **Fine-grained roles / feature ACLs → v1.3 path** (not 1.2). Today RBAC is three global roles (`viewer` / `operator` / `admin`). Future work: per-host and/or per-feature access (e.g. backups only on selected hosts, Docker yes / webshell no, certs read-only). Complements SSO group→role mapping; does **not** require multi-tenant SaaS isolation. Explicitly out of v1.2 scope. See § Quality backlog · [PLAN_v1.1.0.md](PLAN_v1.1.0.md) §6 v1.3.

**Decision (2026-08-17):** **Service migration → v1.4** (not 1.2, not 1.3). Stop-first compose-project move with herder-staged dataset copy, fabric CNAME retarget, both Pi-hole `restartdns`, dest start, TLS/Kuma validate, and per-project host lock (HAOS refuse; Frigate/TPU-class). See [PLAN_v1.4.0.md](PLAN_v1.4.0.md).

**Decision (2026-08-18):** **v1.3.0 train opened** on **`v1.3.0-dev`**. Must: **L** lists · **P** password policy · **T6** account step-up KI · **W-id** Connect as…. Should: **T** remainder · **W-cfg** · **A** · **N2** · **F2**. See [PLAN_v1.3.0.md](PLAN_v1.3.0.md).

**Decision (2026-08-22):** **v1.3.0 feature freeze + QA complete.** Package **1.3.0**. Tagged on `main`. Cap (**W-mux**, **AC-fg**, **N3**, CSP nonces, ACME) stays Cap. Service migration is [v1.4](PLAN_v1.4.0.md).

**Decision (2026-08-25):** **v1.4.0 train opened** on **`v1.4.0-dev`**. Must: **M1–M9** host lock · preflight · stop+copy · DNS **or NPM backend** · dest up · TLS/Kuma · rebind · leftover `compose down` · `devices:` warn · **D-F** demo Files. **M-npm** Must (narrow proxy-host PUT). **M-rm** Should (source remove + volumes) — **landed**, default off. **ACME-in-herder** out. Package version stays `1.3.0` until freeze. `main` stays patchable for **v1.3.x**. See [PLAN_v1.4.0.md](PLAN_v1.4.0.md).

**Decision (2026-09-04):** **v1.4.0 dev freeze** — pending operator QA, screenshot pack, and bugfixes only. User notes [RELEASE_v1.4.0.md](RELEASE_v1.4.0.md). Unit fail-under **62**. Tag / Hub after sign-off.

**Decision (2026-09-06):** **v1.4.0 tagged.** Package **1.4.0**. Kill switch `PIHERDER_SERVICE_MIGRATE` stays **false**. Hub `1.4.0` / `1.4` / `latest`. **M-worker** remains a v1.5 candidate.

**Decision (2026-09-06):** **M-worker** (run `service_migrate` on Celery instead of web `BackgroundTasks`, with progress heartbeats) is a **v1.5.0 candidate** — not 1.4. 1.4 Move stays on the web process; do not recycle **web** during a Move.

**Decision (2026-09-07):** **v1.5.0 train opened** on **`v1.5.0-dev`**. Must: **M-worker**. Should: **N3a** pin/hide/reorder `/reports` cards · **M-hb** heartbeats · **Q**. Discover: **M-undo**, **CSP-n**, **Brand**, **M-flag**, **W-mux**, **HA-p2**, **J-runtime**. **AC-fg out** (park ≥1.6). HAOS path-2 **plugin ships v1.6.0** (discover only in 1.5). Package version stays `1.4.0` until freeze. `main` stays patchable for **v1.4.x**. See [PLAN_v1.5.0.md](PLAN_v1.5.0.md).

**Progress (2026-09-08):** **M-worker landed** (Celery `service_migrate`, dual-host backup mutex). **N3a landed** (cookie `ph_reports_layout`; operator signed). **N3b landed** (Move jobs card). **Q** unit **~70.6%**; CI fail-under **70**. **CSP-n Discover written** (not 1.5 Should; Slice 1 → v1.6). **Bug B-reboot-i:** host Reboot now uses `systemctl reboot --ignore-inhibitors` (logind SSH/GUI/tty). Leftover: recycle web/worker mid-Move live QA, other Discover write-ups, freeze (**M-flag**, tag, Hub).

**Decision (2026-09-08):** **1.x unit coverage end goal is 80%** line on `app` (`--cov=app`). **v1.5 freeze stays 70%**. Raise the CI fail-under in later 1.x minors (typically ~5pp per quality-leaning train) until 80. Same rules as today: mocked service tests first, no 100% target, do not chase router %. 80 is a 1.x ceiling, not a 1.5 leftover.

**Decision (2026-09-08):** **Archive spent 0.x PLAN/RELEASE** is **v1.6** ([PLAN_v1.6.0.md](PLAN_v1.6.0.md) Docs-archive-0x) — not a 1.5 leftover. Stubs at old paths; keep FEATURE_PLAN / ROADMAP / SPEC / ADMIN / 1.0+.

**Decision (2026-09-08):** **CSP-n** Discover: **not 1.5 Should**. 71 inline scripts, 190 `on*` handlers; a nonce on `script-src` drops `'unsafe-inline'` (CSP3). Slice 1 (nonce + `script-src-attr`, style stays unsafe-inline) is **v1.6**. [PLAN_v1.5.0.md](PLAN_v1.5.0.md) §4.

**Decision (2026-09-19):** **v1.6.0 train opened** on **`v1.6.0-dev`**. Must: **HA-p2 Slice 1** (HACS on HA) · **Mux-1** (per-host tmux/screen) · **Q-80** (fail-under **75**). Should: **Slice 1b** · **Docs-archive-0x** · **CSP-n Slice 1** · **Undo-1**. Discover: HA Slice 2, Undo-2, Mux-2. **Brand** and **AC-fg** out (park **v1.7**). J-runtime stays v1.7. Package version stays `1.5.0` until freeze. `main` stays patchable for **v1.5.x**. See [PLAN_v1.6.0.md](PLAN_v1.6.0.md).

**Decision (2026-09-25):** **v1.6.0 tagged.** Package **1.6.0**. Hub `1.6.0` / `1.6` / `latest`. Move stays off.

**Decision (2026-09-25):** **v1.7.0 train opened** on **`v1.7.0-dev`**. Must: **Jr-1** (remaining exclusive jobs onto Celery, host-down wait, running mutate fails honest). Should: **Brand-1** · **Brand-2** · **Jr-2**. Discover: **MCP-1** · **AC-fg** · HA Slice 2 · Undo-2 · Mux-2. CI fail-under stays **75**. Package stays `1.6.0` until freeze. `main` stays patchable for **v1.6.x**. Public demo stays on the 1.6 image. See [PLAN_v1.7.0.md](PLAN_v1.7.0.md).

**Decision (2026-09-25, lock retune):** **MCP-1** is Must and the first slice (separate repo, read-only `/api/v1`). **Jr-1** stays Must, second. **Q** is Should: CI fail-under **75 → 80** (may slip; do not lower 75). **Bak-alt** is Discover: alternate backup destinations (Google Drive, LAN NAS, and similar) under consideration; the rsync directory stays the only implementation. See [PLAN_v1.7.0.md](PLAN_v1.7.0.md).

**Decision (2026-09-26):** **MCP-1** is a read/write client of the bearer API that already exists (`read`, `jobs`, `edit`, `files`). The first cut was stdio in `bjorngluck/piherder-mcp`. See [PLAN_v1.7.0.md](PLAN_v1.7.0.md).

**Decision (2026-09-27):** The primary path is hosted Streamable HTTP at **`POST /mcp`** on the herder, same `ph_` Bearer token. No OAuth and no second service. `uvx piherder-mcp` stays the air-gapped fallback.

**Decision (2026-10-01):** **MCP-svc** is **v1.9.0**. All four one-service jobs join hosted `trigger_job` (`service` + `source_filter`). Herder and piherder-mcp ship together. No confirm dialog on the agent. [DECISION_MCP_SVC.md](DECISION_MCP_SVC.md) · [PLAN_v1.9.0.md](PLAN_v1.9.0.md). Discovery notes stay in [PLAN_v1.8.0.md](PLAN_v1.8.0.md) §14.

**Progress (2026-09-26):** [bjorngluck/piherder-mcp](https://github.com/bjorngluck/piherder-mcp) **0.1.0** (`fcd90cf`) is the stdio client. Operator walk is still open.

**Progress (2026-09-29):** **v1.7.0 tagged** and Hub-published. **v1.8.0** is active on `v1.8.0-dev`. **MCP-jobs** landed. **Bak-alt** discovery is written. The Google Drive copy is built on the branch (Settings → PiHerder backup; walk open; may slip). **HA-vis** is not started. Package stays `1.7.0` until freeze. [PLAN_v1.8.0.md](PLAN_v1.8.0.md).

**Progress (2026-09-21):** **Q-80 met** — compose suite **75.04%** (35893/47833); CI `--cov-fail-under=75`. Mux-1 and HA-p2 Slice 1 are on the branch; operator QA still open. **Docs-archive-0x**, **Slice 1b** (plugin **0.2.3**), **CSP-n Slice 1**, and **Undo-1** landed on `v1.6.0-dev`. Home installs enforce the script nonce. The public demo is on this branch and stays Report-Only.

**Decision (2026-08-19):** **Slice 1 Deep landed** (P + T1–T6). **Slice 2 Deep landed** (W-cfg). **Slice 3 Deep landed** (L). **Slice 4 Deep landed** (W-id). **Slice 5 Deep landed** (W-audit). **Slice 6 Deep landed** (A). **Slice 7 N2:** `/reports` is history (backups, OS patches, LAN live, Docker, console) — not Grafana, not status portlets. **F Deep (2026-08-20):** Host Files explorer (flag off): edit, zip, perms, search, move, folder upload, preview, `.env` step-up, thin Docker volumes/`docker cp`. API Files expansions → v1.4+ under consideration.

**Decision (2026-10-01):** **v1.9.0 train opened** on **`v1.9.0-dev`**. Landed on the branch: **MCP-svc** · **LAN NAS / SMB** (Drive and SMB both live) · **Move default-on** (UI, card, `POST /moves`) · **Remove** one dest (#25) · **HA Slice 3** plugin **0.5.0**, poll-only · **CSP Slice 2**. **OneDrive** stays discovery-only. Discover: **Path C** · **MCP OAuth**. Freeze-only: herder **1.9.0**. Package stays `1.8.1` until the v1.9 freeze. The image tag stays **1.8.1**. Public demo stays on the 1.7 image. See [PLAN_v1.9.0.md](PLAN_v1.9.0.md).

**Progress (2026-10-02):** Operator QA signed, including the 1.8 regression. **Code freeze** is set. Package stays **1.8.1**. Tag and Hub are not cut. **Copy now** is deferred to **v1.10**, with a full copy test that includes OneDrive, after a separate NAS is set up. See [QA_v1.9.0.md](QA_v1.9.0.md) · [RELEASE_v1.9.0.md](RELEASE_v1.9.0.md).

**Decision (2026-10-01):** **Supply-chain locks** are refreshed on **`v1.9.0-dev`**. The three lockfiles pin PyJWT **2.15.1** and urllib3 **2.8.0**. `pip-audit` on the runtime lock was clean. Dependabot alerts stay open until these pins are on `main`. A **v1.8.x** patch may carry the same bump first. Deferred follow-ons: `dependabot.yml`, Dependabot security updates, CodeQL, Actions SHA pins, and `CODEOWNERS`. [piherder-ha](https://github.com/bjorngluck/piherder-ha) and [piherder-mcp](https://github.com/bjorngluck/piherder-mcp) stay ecosystem follow-ups. See [PLAN_v1.9.0.md](PLAN_v1.9.0.md) §4.

**Decision (2026-10-02):** **v1.10.0 train opened** on **`v1.10.0-dev`**. Must: NAS **Copy now**, selectable **OneDrive**, **MCP OAuth**, copy the herder self-backup, `dependabot.yml`, and close the matching Dependabot alerts. Should: **N3c** first slice, the public demo on the latest release image, sibling-repo Dependabot. Discover: **Path C**. Template fleet overview is on the template page. Package stays `1.9.0` until freeze. The public demo reports **1.9.0** from `main`, not from this branch. Putting the Home Assistant plugin inside the image is not a backlog row. See [PLAN_v1.10.0.md](PLAN_v1.10.0.md).

**Progress (2026-10-04):** [QA_v1.10.0.md](QA_v1.10.0.md) is signed, including **MCP OAuth**. Cursor shows one HTTP server per URL, so that walk used one entry and no pasted bearer. Tools listed and `health` answered.

**Progress (2026-10-05):** Released. Tag **v1.10.0**. Hub `1.10.0` / `1.10` / `latest`. Package **1.10.0**. [RELEASE_v1.10.0.md](RELEASE_v1.10.0.md).

**Decision (2026-10-06):** **v1.11.0 train opened** on **`v1.11.0-dev`**. Must: a passkey counts as 2FA when Force 2FA is on, the Path C decision, and the Path C build. Path C is opt-in beside the pull. The operator picks one or more saved destinations. rclone reads the original files in place and is copied for the run. Other hosts still rsync onto `/backups`. Should: MCP Move, MCP nmap. Discover: NPM CRUD, remote restore, git-rich onboard. borg, kopia, rclone crypt, and optional AI are not planned. The package on that day was `1.10.0`. The public demo is not pointed at this branch. Putting the Home Assistant plugin inside the image is not a backlog row. See [PLAN_v1.11.0.md](PLAN_v1.11.0.md).

**Progress (2026-10-07):** Path C on `v1.11.0-dev` reads the original files in place. There is no second copy on the host. Save requires a ticked destination. The least-privilege script allows `/var/lib/piherder/rclone` for that run. A finished direct Backup job and its audit row name the destination. The sign-in stays out. Hosted `/mcp` can start a stop-first Move and can read or start a LAN Discovery scan of the saved ranges. Undo stays out. Adapter **[0.4.2](https://github.com/bjorngluck/piherder-mcp/releases/tag/v0.4.2)** is on PyPI. `uvx piherder-mcp` installs it. It lists the LAN Discovery device tools from issue [#34](https://github.com/bjorngluck/piherder/issues/34) and sends `confirm=true` on purge. **0.4.1** omits that query. A cached **0.4.0** does not send those device tools. Operator walks in [QA_v1.11.0.md](QA_v1.11.0.md) are still empty. The package on that day was `1.10.0`.

**Notes (2026-10-08):** NPM CRUD and remote restore moved to [PLAN_v1.12.0.md](PLAN_v1.12.0.md). That plan also notes an optional flag for API and MCP read audit, and the 15-minute `host_facts` snapshot kept out of the default Jobs and Audit lists. Nothing there was built. The branch was still uncut on that day.

**Decision (2026-10-18):** **v1.12.0 train opened** on **`v1.12.0-dev`** after **v1.11.0** shipped. Must: quieter Jobs and Audit lists (optional read audit, `host_facts` out of the default lists), a critical alert when a Drive, OneDrive, or LAN share credential expires or is rejected, the self-backup last-success line, an admin alert, the image update flag ([#47](https://github.com/bjorngluck/piherder/issues/47)), an OS end-of-life warning ([#49](https://github.com/bjorngluck/piherder/issues/49)), the update-check gap, and git checkout ownership. Should: direct copy on a different CPU, missed scheduled run, copy before the backups, Docker prune ([#48](https://github.com/bjorngluck/piherder/issues/48)), scheduler visibility, OS patch error output, backup time on the next adapter cut, the adapter readme badge, the history sweep, the supply-chain pass, and the push denylist. Discover: remote restore, a direct hop that does not wait on a stuck folder hop, NPM CRUD, and a read-only admin API. [#50](https://github.com/bjorngluck/piherder/issues/50) is Later. Package stays `1.11.0`. The public demo is not pointed at this branch. See [PLAN_v1.12.0.md](PLAN_v1.12.0.md).

**Notes (2026-10-19):** Build cache and buildx cache are [v1.13 notes](PLAN_v1.13.0.md). The host page, the token API, and hosted MCP should be able to clear them. Not on the v1.12 train. Not built.

**Decision (2026-10-23):** **v1.13.0 train opened** on **`v1.13.0-dev`** after **v1.12.1** shipped. Must: restore ownership, and a possible NIC change notice ([#50](https://github.com/bjorngluck/piherder/issues/50)). Should: the backup stagger must not reuse a minute past about 1,320 hosts, Docker build cache and buildx cache, a host prune schedule with volumes left off it, dangling images after a successful update, a stuck-queue alert, an OAuth token name suffix, and one `get_engine()`. Nothing was voted Discover, Later, or Out. Package stays `1.12.1`. The public demo is not pointed at this branch. See [PLAN_v1.13.0.md](PLAN_v1.13.0.md).

**Progress (2026-10-23):** Must and Should code and documentation are on `v1.13.0-dev`. Daily backup minutes cover all 1,440 slots. Host tool bootstrap is `POST /servers/{id}/host-deps/bootstrap` with audit action `host_bootstrap`. QA walks are signed 2026-10-25. Code freeze is set 2026-10-25. About Docker prune and Docker cleanup frames are wired 2026-10-26. Host bootstrap is wired. NIC change and the stuck-queue frames are wired. Pull request [#60](https://github.com/bjorngluck/piherder/pull/60) is open. Package stays `1.12.1`. About and the footer stay **1.12.1**. Published adapter stays **0.4.3**. Hosted `/mcp` lists `list_alerts`, `prune_build_cache`, and `replace_stale_mac` ahead of that adapter. The public demo is not pointed at this branch. Not tagged.

**Progress (2026-10-20):** Must is in on `v1.12.0-dev`. Direct copy on a different CPU is in: the image carries rclone for amd64 and arm64, and the straight-out tick is greyed out when host facts name another CPU. A host backup or container check that does not start within 15 minutes of its slot opens a warning, and the next success resolves it. A destination copy scheduled earlier the same day than a ticked host backup opens a warning and names those hosts. `list_servers` and `get_server` return the effective backup time, the next run, and whether that job is registered. The adapter package that names those fields ships with the herder. Docker prune is a job from the host page, the token API, and hosted MCP. Unused volumes needed a confirm on the host page. The GitHub adapter readme badges herder v1.12.0. About opens scheduled jobs by type, with each host's last run and next fire. An OS patch job keeps apt's error output, including when sudo drops DEBIAN_FRONTEND. The history sweep is in on this tree. The push denylist checks added lines when its secret is set. The three lockfiles pin Mako 1.4.3 and multidict 6.9.1. Actions stay on major tags. Open Dependabot alerts on main clear when this branch lands. This branch pins aiohttp 3.14.4, yarl 1.25.1, Mako 1.4.3, and multidict 6.9.1. Adapter **0.4.3** is on PyPI and includes that readme. Remote restore, a direct hop that does not wait on a stuck folder row, NPM proxy create/edit/delete, and a read-only admin API are in. Draft notes: [RELEASE_v1.12.0.md](RELEASE_v1.12.0.md). Operator walks in [QA_v1.12.0.md](QA_v1.12.0.md) are signed 2026-10-20. Code freeze is set. Screenshots are captured and wired. Issues [#47](https://github.com/bjorngluck/piherder/issues/47), [#48](https://github.com/bjorngluck/piherder/issues/48), [#49](https://github.com/bjorngluck/piherder/issues/49), and [#50](https://github.com/bjorngluck/piherder/issues/50) stay open. Package stays `1.11.0`.

**Note:** Multi-arch image: [bjorngluck/piherder](https://hub.docker.com/r/bjorngluck/piherder). Release line **v1.12.1**: `1.12.1` / `1.12` / `latest`. Pin `1.12.0` stays that patch. Pin `1.11.1` / `1.11` is the previous minor image. Pins `1.10.1` / `1.10`, `1.9.0` / `1.9`, `1.8.1` / `1.8`, and `1.8.0` remain valid. Notes: [RELEASE_v1.12.1.md](RELEASE_v1.12.1.md) · [PLAN_v1.12.0.md](PLAN_v1.12.0.md). The train that shipped v1.12.0 opened on `v1.12.0-dev`: [PLAN_v1.12.0.md](PLAN_v1.12.0.md). Train: [PLAN_v1.13.0.md](PLAN_v1.13.0.md) on `v1.13.0-dev`. Not an upgrade path.

---

## Horizon 0 — Production readiness (v0.2)

| Item | Notes |
|------|--------|
| Docker Hub (or GHCR) image | Documented pull path; tags `0.2.x` + `latest` when published |
| Clean compose example | Relative volumes; no `~/` bind-mount assumptions |
| Token REST API | Admin-managed Bearer tokens: `read`/`jobs`/`edit` + feature scopes + IP allowlist; [API.md](API.md) |
| Production ADMIN guide | TLS, upgrades, metrics scrape, webhooks → Signal |
| Community scaffolding | SECURITY.md, Discussions/Discord pointers in README |

**Out of scope for H0:** templates, Grafana product UI, HA plugin, AI.  
**v0.2.0 ship bar (git tag):** compose defaults + token REST + prod docs + H0.5 reliability.  
Uptime Kuma (H1) also landed on `main` before the tag and is included.  
**Optional:** multi-arch image on Docker Hub/GHCR ([PUBLISH_IMAGE.md](PUBLISH_IMAGE.md)).

---

## Horizon 0.5 — Platform reliability & scale (v0.2.x)

Ops hardening that sits **between** production install and product integrations. Implementation order:

| # | Item | Stance | Notes |
|---|------|--------|-------|
| **1** | **Remote host dependency check** | **Done** (v0.2.x) | Read-only chips on server detail; re-check under **SSH access** (and auto after **Test connection** / key deploy / least-priv). Probes tools for **enabled** features (`rsync`, sudo/plain rsync, `docker`, `apt`). Hints only. The check does not install packages. On `v1.13.0-dev`, **Bootstrap missing tools** is a separate operator action. |
| **2** | **Settings → Status tab** | **Done** (v0.2.x) | Admin **Status** tab: web, PostgreSQL, Redis, Celery (nodes + pool slots), APScheduler, **mount free** (fast). Backup tree `du` / per-host folders **on demand** (View details). Manual + every 2 min poll; alerts on state change; `/metrics` from last check. |
| **2b** | **DB retention / data grooming** | **Done** (RC3 stream **R1**, 2026-07-19) | Settings → **Stale data cleanup**: opt-in schedule + Run now · job `stale_data_cleanup` · Jobs + Audit (default 30d each when on) · optional nmap runs/XML. Never deletes pending/running. Distinct from per-server **backup file** retention. See [PLAN_v0.8.0.md](archive/v0/PLAN_v0.8.0.md) § **R** · wiki [Settings](../wiki/operations/settings.md#stale-data-cleanup). |
| **2c** | **Entity delete cascades** | **Partial today** · matrix later | **Server remove:** cancel jobs, drop compose drafts, DNS cleanup, **null** job/audit FKs (history kept) — documented. Product trees (integrations, nmap devices, cert maps, annotations) need explicit cascade + UI preview. Never silent remote wipe. |
| **3** | **Multi-worker** | **Done** (v0.2.x) | Celery `CELERY_CONCURRENCY` (default **2** = pool slots in one node); Redis **per-server backup mutex**; parallel across hosts. Prefer raising concurrency over multiple nodes unless HA/scale-out. Shared `/backups`; cancel + lock TTL intact. |
| **4** | **Deploy topologies** | Docs only | See [Deployment architecture](#deployment-architecture) — Compose supported; k8s / bare install **under consideration only**. |

### Remote dependency check (detail)

A host can accept an SSH key while missing tools required for backups or Docker. Probe after key deploy / least-priv, after **Test connection**, or via **SSH access → Check dependencies**. Server detail shows the last snapshot only. Severity depends on **enabled** features:

| Check | Required when |
|-------|----------------|
| SSH + shell | always |
| `rsync` on PATH | backups enabled |
| `sudo -n rsync` or plain rsync (root/HAOS) | backups enabled (same path as runtime backup probe) |
| `docker` (+ group/socket if practical) | container feature on |
| `apt-get` / apt | OS patch on |

### Stack Status tab (detail)

| Component | Check idea |
|-----------|------------|
| Web | Process self / `/health` |
| PostgreSQL | `SELECT 1` (already partial on `/metrics`) |
| Redis | Broker ping |
| Celery | `inspect().ping()` + `stats()` → **nodes** and **pool slots** (`CELERY_CONCURRENCY`) |
| APScheduler | Running + jobs registered |
| Disk (fast) | Mount free space on `/backups`, `/data`, `/herder_backups` (deduped by device) |
| Disk (lazy) | Full tree size + top-level host folders under `/backups` — **View details** only (`GET …/status/backup-usage`) |

Notifications must **not** spam: only on state transition (plus optional cooldown). Scheduled/Check now stay fast; expensive `du` is never part of the default poll.

### Multi-worker (implemented)

- **Default:** one `celery-worker` container with `CELERY_CONCURRENCY=2` (two **pool slots**, one **node**). Override in `.env`.  
- **Nodes vs slots:** pool children run backups independently. Two nodes only help HA / multi-machine scale — not required for “two parallel backups.”  
- **Mutex:** Redis key `piherder:server_lock:backup:{server_id}` (SET NX + token release). Busy tasks requeue (~20s) until free or ~1h timeout; job stays `pending` with `waiting_for_server`.  
- **Parallelism:** different servers at once; same server serializes. Patch, checks, stack jobs, templates, `host_reboot`, and `host_facts` run as Celery `exclusive_job` on the default queue (DB exclusive; no backup mutex). `retention` and `herder_backup` run as Celery `housekeeping_job` and do not take a host slot.  
- **Cancel:** `Job.celery_task_id` + `revoke(terminate=True)`; lock released in task `finally` (or TTL on crash).  
- **Scale:** raise `CELERY_CONCURRENCY` first; multi-container needs shared volumes and no fixed `container_name` (`docker compose up --scale celery-worker=N`).  
- **Ops:** Settings → Status shows e.g. `1 node(s) · 2 pool slot(s)`; metrics expose `piherder_celery_workers` (nodes) and `piherder_celery_pool_slots`.  
- **Env catalog:** [`.env.example`](../.env.example).

---

## Deployment architecture

**Committed / supported today:** single **Docker Compose** stack (`web`, `db`, `redis`, `celery-worker`, `caddy`) as in this repo. That is the primary install and upgrade path.

| Topology | Stance | Notes |
|----------|--------|-------|
| **Docker Compose** | **Supported** | Default; documented volumes, TLS, upgrades |
| **Kubernetes** | **Under consideration only** | No Helm chart or delivery date. Needs PVC story for backups, secrets, multi-writer rsync, scheduler singleton |
| **Local / bare install** | **Under consideration only** | No dual-path installer. Would mean systemd + venv + Postgres/Redis on the host — high docs tax |

Do **not** treat k8s or bare-metal as promised deliverables in H0–H2 success criteria.

---

## Horizon 1 — Integration hub (v0.3)

Read-mostly integrations: config + status + deep links + **server / host / Docker bindings**.

| Item | Status |
|------|--------|
| Integration registry + **Catalog** nav (`/catalog` → Integrations; Settings-style tabs) | **Shipped** |
| **Uptime Kuma** — API key + `/metrics`; SSH + host service + Docker bindings; TLS; deep links; notifications; Services pages; logos | **Shipped** |
| **Grafana** — service account token; health; inventory; kinds (metrics/containers/logs); query templates; server + Docker deep links | **Shipped** (v0.3.0) |
| Multi Pi-hole (v6) + NPM + managed certs | **Shipped** (v0.5.0 track) — [FEATURE_PLAN_PIHOLE_NPM_CERTS.md](FEATURE_PLAN_PIHOLE_NPM_CERTS.md) |
| HA / Frigate / n8n generic URL | **Shipped** (v1.1 — bookmark + probe + Services chips; not deep adapters) |

**Uptime Kuma (shipped detail):**

- Auth: API key on `GET /metrics`; optional Kuma login for numeric `/dashboard/{id}` map (Kuma 1.23 often lacks `monitor_id` in metrics).
- Scopes: SSH per server; **host services** (e.g. HAOS); **Docker project/container**.
- UI: Integrations, server **Services**, fleet **`/services`** icon grid, dashboard Services tile, Docker chips.
- Logos: favicon discovery + upload under `DATA_ROOT/service_logos/`.

**Grafana (shipped detail — v0.3.0):**

- Auth: optional service account Bearer token; health without token; inventory requires token.
- Bindings `role=dashboard` with **kind** metrics | containers | logs; Docker scope optional.
- Templates: host metrics, container host, per-container, logs — all `var-` query strings with placeholders.
- UI: Integrations detail (Settings-style tabs; Inventory preferred names; bind Clone/Remove); server detail rows; Docker **Grafana** chip + ⋯ **Open in Grafana** + expanded-row links (mobile-friendly).
- DR: rows in herder self-backup; same `PIHERDER_MASTER_KEY` for token decrypt.

**Design:** [FEATURE_PLAN_INTEGRATIONS.md](FEATURE_PLAN_INTEGRATIONS.md) · **Ops:** [ADMIN.md](ADMIN.md) § Uptime Kuma / Grafana

---

## Horizon 2 — Service deployment templates (v0.4)

Versioned **templates**: compose/install recipe + variables + post-deploy checklist/actions.

### Phase 1 — v0.4.0 (ship bar)

1. Pick a template (or blank / import)  
2. Configure variables (secrets generated or entered)  
3. Select host (Docker inventory counts)  
4. **Preview → confirm → audit**; store encrypted desired state V1  
5. Manual DNS checklist (no API automation yet)  
6. Optional 2FA gate for deploy / secret view  

**OOTB pack:** Nginx Proxy Manager, Uptime Kuma, Pi-hole, Grafana.  
**Plan:** [FEATURE_PLAN_TEMPLATES.md](FEATURE_PLAN_TEMPLATES.md) · [PLAN_v0.4.0.md](archive/v0/PLAN_v0.4.0.md)

### Phase 2 — v0.5.0 (ops + RC; single target)

**Plan:** [PLAN_v0.5.0.md](archive/v0/PLAN_v0.5.0.md)

**Must-have / primary:**

- Scheduled **config drift** validation vs desired state; alert + audit — **done**  
- Migrate existing host `.env` into PiHerder encrypted store — **done**  
- Template UX polish (redeploy volume editor, from-host edge cases) — **done**  
- Restore service from backup **+ last known config** from PiHerder — **done**  
- Production user wiki + dev wiki (scaffold **live**; screenshots ongoing)  
- Docker Hub / GHCR multi-arch image  
- RC freeze bar (pytest, smoke, secret-path review)  
- **Audit client IP** on request-driven events (Caddy XFF) — **done**  
- Pi-hole multi + NPM RO + managed certs — **done** (workstream F)  

**Nice-to-have in same tag (partially landed):**

- **Git** template catalog pull (preview before enable)  
- ~~NPM connector~~ **done**  
- ~~Stack Docker Deploy/Check as Jobs + live log (B07)~~ **done**  
- B08 logos in self-backup · B09 push on auto-resolve — **done**  
- Template deploy as Jobs + live log (**done** in 0.6; preview/from-host may still use wait modal)  
- Contribute path remains Issues/PR for builtin inclusion  

**Secrets stance (home production):** templates use **locked-down host `.env` (`chmod 600`)** + PiHerder encrypted source of truth; restarts do not call PiHerder. Advanced options (Swarm secrets, vault, sealed host blob) stay **post-0.5 / Horizon 3** exploration — not the default path.

Curated pack beyond the four stacks (Frigate, HA, n8n, media…) and DNS provider automation remain **post-RC**.

---

## Quality & platform (post-RC / post-1.0 first production)

**Out of v0.5.0 freeze.** After the first RC tag and first official production release, raise confidence with automated depth — not a second feature stream during QA.

| Track | Direction |
|-------|-----------|
| **Unit / service coverage** | Stepped freeze bars: **0.8 ~50%** · **0.9 ≥55%** · **1.4 ≥62%** · **1.5 ≥70%** · **1.6 ≥75%** (CI fail-under **75**). **v1.7** raised the fail-under to **80** (compose **81.01%**, 39638/48927). The 1.x ceiling. Critical paths first; **no** 100% target; prefer service tests over router %. See [PLAN_v1.7.0.md](PLAN_v1.7.0.md). |
| **HTTP smoke (pytest TestClient)** | **Done (0.8)** — auth redirects + main shells + seeded surfaces; extend when routes land. |
| **UI walkthrough — Playwright** | **Must since v0.7.0** — shell + wizard + B6 + nmap shells. **v0.9 rule:** any UX/code touched in the release gets **basic** E2E coverage (no live SSH/nmap/HA in CI). |
| **Dependency hygiene** | **Done for RC path:** `uv.lock` + hashed `requirements*.lock.txt`; Dockerfile/CI install with `--require-hashes`. Ongoing: periodic `pip-audit` / Dependabot; intentional bumps via `scripts/refresh-lockfiles.sh`. **v1.9.0-dev** pins PyJWT **2.15.1** and urllib3 **2.8.0**. Alerts close after `main` has those pins. [PLAN_v1.9.0.md](PLAN_v1.9.0.md) §4. |
| **JWT stack** | **Done (pre-0.5.0 tag):** sessions use **PyJWT[crypto]** HS256 — `python-jose` / `ecdsa` removed. |
| **Custom branding** | **v1.5 Discover written (Brand)** — wordmark + one accent; hide Catalog in nav; official mark + primary red stay. **Brand-1** and **Brand-2** shipped in **v1.7.0** (Settings → General → Instance). Operator signed 2026-09-27. Not in the **1.6** image. No theme engine. [PLAN_v1.7.0.md](PLAN_v1.7.0.md). |
| **Custom password policy** | Admin-configurable policy (min length, required classes, optional specials) instead of fixed code defaults. Soft max remains ~72 characters (storage limit). **Landed on `v1.3.0-dev` (slice 1 / P)** — Settings → Security. [PLAN_v1.3.0.md](PLAN_v1.3.0.md). |
| **Console timeouts / concurrency (W-cfg)** | Idle, max session, slot caps, ticket, park hold, bind, revalidate, scrollback in Settings. Kill switch stays `PIHERDER_SSH_CONSOLE`. **Landed on `v1.3.0-dev` (slice 2 Deep).** [web SSH](../wiki/day-to-day/web-ssh-console.md). |
| **Fleet lists (L)** | Shared pager + page size + smart free-text on Servers, Docker stacks, discovery list. **Landed on `v1.3.0-dev` (slice 3 Deep).** |
| **Human-readable schedules (E6)** | **Shipped v1.1** — shared `cron_human` + presets on schedule surfaces. |
| **Selectable hero stats (E9)** | **Discovery needed (post-1.0)** — user-selectable pulse metrics on ops heroes; preference model + metric registry. Non-committed roadmap only. |
| **Templates catalog redesign (E11)** | **Discovery needed (H3 / post-1.0)** — table/filter layout, extra config files (e.g. CA Advisor). **0.9 stretch done:** OOTB / Yours badges + section groups. Full redesign separate. See [FEATURE_PLAN_TEMPLATES.md](FEATURE_PLAN_TEMPLATES.md). |
| **Password reset (G)** | **G2-lite in 1.0:** admin OOB Users recovery. **G1-lite in v1.1:** email self-reset when SMTP configured (Settings → Alerts). **G2-mail** invite/OTP polish → **v1.2**. |
| **Email / channels (H)** | **H-lite + Wh-lite in v1.1** — Settings → Alerts (SMTP test + alert mail; webhook UI + event filters; env `WEBHOOK_*` fallback). **v1.3 Stream A:** per-category policy + map/discovery types + channel category allowlist. Full SIEM / PagerDuty stay out. |
| **WebAuthn / passkeys** | **→ v1.2** — second-factor passkeys first; coexist with TOTP + backup codes. Not v1.1. |
| **Favourites / shortcuts (J)** | **Shipped v1.1** — header ★ pins (host / app / integration). |
| **Cross-host feature jump (K)** | **Shipped v1.1** — Jump host on Overview / Docker / Backups / Services. |
| **Quick editor scope (L)** | **Lean no** for `.env`/sidecars in quick editor; full editor only — document in UI. Open discussion only. |
| **Template fleet deployment overview (M)** | **Post-1.0** — which hosts/services have a given template (beyond stack-level badge). |
| **Insights / custom dashboards (N)** | **N2 shipped v1.3** — `/reports` history. **N3a + N3b landed on `v1.5.0-dev`** — pin/hide/reorder + **Move jobs** card (count / fail / last dest). **N3c** widget picker stays Out. Not Grafana-in-herder. [PLAN_v1.5.0.md](PLAN_v1.5.0.md). |
| **Host files (F)** | **→ v1.3 Stream F Deep** — host **Files** button + explorer (edit/zip/perms/search/move/preview/folder upload/`.env` step-up; thin Docker volumes + `docker cp` into the jail). Fleet + privileged. API `files` fleet list/get/put only; richer API **under consideration v1.4+**. Not console zmodem. [PLAN_v1.3.0.md](PLAN_v1.3.0.md). |
| **Service migration (M)** | **v1.4 Stream M tagged** — move one compose project host→host with dataset copy, fabric CNAME **or NPM backend** retarget + both Pi-hole resolver restarts, TLS/Kuma validate, and per-project **host lock** (HAOS / hardware). Leftover wipe is Should. **v1.5 M-worker landed** — same pipeline on Celery; recycle web is safe. [RELEASE_v1.4.0.md](RELEASE_v1.4.0.md) · [PLAN_v1.5.0.md](PLAN_v1.5.0.md) · [FEATURE_PLAN_SERVICE_MIGRATION.md](FEATURE_PLAN_SERVICE_MIGRATION.md). |
| **Web console host mux (`screen`/`tmux`)** | **v1.6 Mux-1 shipped** — opt-in per host; tmux then screen else PTY; herder park stays. **Mux-2** (v1.8, built on `v1.8.0-dev`) lists and kills leftover `ph-u*` sessions on SSH access. Remove server still does not `kill-server`. [PLAN_v1.6.0.md](PLAN_v1.6.0.md) · [PLAN_v1.8.0.md](PLAN_v1.8.0.md). |
| **Git-rich service onboard (Q)** | **v1.11 Should, landed.** Docker → Repository. Attach a remote, pick a branch or a tag, mark a newer tag, stop when a tracked file differs. No deploy. Walk empty. |
| **Discovery hygiene (S)** | **S1–S4 shipped v1.1** — last seen, hide, purge, filters. Residual **S-hb**; **S-icon** → map interactivity M1 ([FEATURE_PLAN_MAP_INTERACTIVITY.md](FEATURE_PLAN_MAP_INTERACTIVITY.md)). |
| **API management (Y)** | **Shipped v1.1 (partial)** — Settings → API **Try a token** + OpenAPI / ReDoc deep links. |
| **SSO / OIDC (Z)** | **→ v1.2 Stream S** — BYO OIDC, groups → roles, link/unlink + optional password remove; [FEATURE_PLAN_SSO_OIDC.md](FEATURE_PLAN_SSO_OIDC.md). |
| **Fine-grained roles / feature ACLs (AC-fg)** | **v1.7 Discover.** Three global roles stay. No schema until the spike is promoted. **Not** multi-tenant SaaS. [PLAN_v1.7.0.md](PLAN_v1.7.0.md). |
| **Trusted device detail (AB)** | **Shipped v1.1** — type, last IP, rename; **AB-polish** ✎ edit control (not always-visible form). |

### Playwright phases

| Phase | Scope | Goal | Stance |
|-------|--------|------|--------|
| **A — Smoke** | Login → Dashboard, Servers, Catalog (Integrations / Certificates / Templates / Network maps), Jobs, Audit, Settings; one theme toggle | “Shell still works” on every PR/main | **Done** for 0.7 product (tag reconfirm) |
| **B — Critical paths** | **v0.7:** add-host wizard (primary CTA, identity/trust, save & exit, advanced form); later: template first step, cert list chrome, bulk bar, B6 viewer | Catch HTMX/form regressions on money paths | **Wizard slice done** in 0.7; expand in **0.8 RC3** |
| **C — Optional depth** | Screenshot baselines on 3–5 pages; a11y (`axe`) on main shells | Visual/a11y guardrails without full matrix | **Out of 0.7** → capacity in **0.8+** |

**0.7 defaults (landed):** Chromium only · compose set under project `piherder` · no live SSH in CI · failure traces as CI artifacts · wiki PNG pack remains **manual**.

Docs screenshots stay **light + desktop** by default; a couple of showcase shots for dark/mobile only.

---

## Horizon 2.5 — Service fabric & topology (post-0.5 / pre-1.0)

**Network maps / DNS fabric** (host A + service names, Pi-hole adopt, Hosts map + Path map, LAN/gateway/public IP, cloud hosts, optional Kuma on router/WAN, mobile list-first + fullscreen vs hamburger) lands in **v0.5.0**. Next topology depth:

**Living design:** [FEATURE_PLAN_RUNTIME_TOPOLOGY.md](FEATURE_PLAN_RUNTIME_TOPOLOGY.md) — dual altitude (customer path vs runtime stack), expand-one-stack, suggest + **manual** dependency edges, Kuma HTTP/TCP/Docker mapping.

| Item | Direction |
|------|-----------|
| **Service → container mapping** | **Done (H2):** Stack panel + map expand from path/project; Docker inventory + compose graph |
| **Container dependency graph** | **Done (H2):** suggest/accept/dismiss + manual `RuntimeEdge`; compose `depends_on` + heuristics |
| **Expand stack on map** | **Done (H2):** sideways fan (edge/app/queue/data); stack order drives column L→R; panel owns deep-links (no map chips) |
| **Stack container order** | **Done:** long-press/drag reorder; `stack_container_order_json`; e.g. celery last → queue column rightmost |
| **Published ports on maps** | **M3–M4 landed (v1.1)** — progressive host/device expand (compact → ports → by-service), stack container chips, sticky roles — [FEATURE_PLAN_MAP_INTERACTIVITY.md](FEATURE_PLAN_MAP_INTERACTIVITY.md); M5 custom pack still roadmap |
| **Monitoring coverage audit** | **Done (H3):** `/dns/coverage` + hub teaser; optional inventory-down alerts for Kuma-bound containers |
| **Configurable columns / link-to-column** | **Later** (post-0.6 residual) — operator-defined map columns and explicit edge placement (runtime topology § 12b) |
| **LAN discovery (nmap-class)** | **Product complete (N0–N10)** — worker, devices, network modal, multi-schedule **edit**, vuln pack, **script presets**, kind heuristics + **override**, **map identity** (name + gateway role), **known/new** + MAC/DHCP, **Hosts map** dual compact/full + radar chrome + **1:1** compact fit, fleet soft embed, unit/E2E shells — **v0.8.0 RC3** remaining for stream N: **screenshots** ([FEATURE_PLAN_LAN_NMAP.md](FEATURE_PLAN_LAN_NMAP.md) · wiki [lan-discovery](../wiki/integrations/lan-discovery.md)); orthogonal to stack deps |
| **Discovery map icons / shapes** | **M1 landed (v1.1)** — canned glyphs by `device_kind`; custom pack later (M5) — [FEATURE_PLAN_MAP_INTERACTIVITY.md](FEATURE_PLAN_MAP_INTERACTIVITY.md) |
| **Map focus pop-out** | **M2 landed (v1.1)** — locked selection enlarges node (~1.30×); hover stroke-only — same feature plan |
| **Discovery service / port labels** | **M3+M4 landed (v1.1)** — stack roles + progressive map expand (fleet + discovered) + host ports panel + sticky `PortAnnotation` — [FEATURE_PLAN_MAP_INTERACTIVITY.md](FEATURE_PLAN_MAP_INTERACTIVITY.md); M5 custom pack still roadmap |
| **Nmap dual-layout / modal HTTP tests** | **Future (P2)** — unit coverage for dual SVG attrs + HTTP redirect contracts for map identity / return_tab |
| **Nmap worker heartbeat on boot** | **Future (P2)** — touch scanner-online heartbeat when worker process starts, not only mid-scan |
| **Richer topology** | Focused dep edges polish, force LAN/cloud overrides |
| **External DNS providers** | Cloudflare (etc.) automation; until then external checklist remains |
| **Service migrate / remove** | **→ v1.4 Stream M tagged** — pipeline + **M-rm** leftover wipe (default off). [RELEASE_v1.4.0.md](RELEASE_v1.4.0.md) · [PLAN_v1.4.0.md](PLAN_v1.4.0.md) · wiki [Move a service](../wiki/docker/service-migration.md) |

**Design principle:** one **entity graph** (name, NPM, host, project, container, volume, dep edge, monitor bind, discovered device) — views are projections, not separate data models.

**v0.6 track (closed):** H3 coverage + H2 runtime topology (panel, edges, expand, order) shipped — [FEATURE_PLAN_RUNTIME_TOPOLOGY.md](FEATURE_PLAN_RUNTIME_TOPOLOGY.md). **v0.7:** annotations + compose sets. Residual column/layout polish later. **H1 nmap → v0.8.0 RC3.**

---

## Horizon 2.75 — Host lifecycle & operator console (post-RC)

**Captured:** 2026-07-17 (operator planning discussion).  
**Feature plan:** [FEATURE_PLAN_HOST_LIFECYCLE.md](FEATURE_PLAN_HOST_LIFECYCLE.md) (phases P1–P5, UX sketches, acceptance criteria, security bar).  
**Stance:** **P1 Docker bulk** shipped in **v0.6.0**. **P2 wizard product-done in v0.7.0** ([PLAN_v0.7.0.md](archive/v0/PLAN_v0.7.0.md)). **P3** capacity in **v0.8.0 RC3** ([PLAN_v0.8.0.md](archive/v0/PLAN_v0.8.0.md)); P4 to P5 later / not required for minimal **1.0.0**.

These ideas deepen **day-to-day host operations** and **first-time host bring-up**. They sit next to H2.5 (topology) but focus on **SSH lifecycle** rather than DNS/proxy graphs.

### Themes (operator intent)

| Theme | Intent |
|-------|--------|
| **Docker project bulk control** | From a host Docker / stack UI: **start / stop / restart all services** in a project (and later multi-project bulk) without one-by-one container actions |
| **Richer host health** | More **host stats**, **healthchecks**, and **safe remote commands** from the UI (beyond today’s short system-info snapshot) |
| **In-browser SSH console** | Web terminal with **key-based credential injection** so operators never paste private keys into a laptop SSH client |
| **Wizard onboarding** | Guided multi-step “add host” instead of form → SSH access panel discovery |
| **Bootstrap / first boot** | Scripts + settings to create the **PiHerder user**, sudoers/ACL, hostname (and maybe IP), report DHCP-assigned address on first boot, create **Pi-hole / DNS** records |

### Recommended order (risk vs value)

| # | Item | Effort | Risk | Why this order |
|---|------|--------|------|----------------|
| **1** | **Docker bulk start/stop/restart** (project-level, then optional multi-select) | Low–med | Low | Extends existing Docker actions + Jobs/Audit pattern; high weekly value; no new trust model |
| **2** | **Improved add-host wizard** (UI orchestration of today’s steps) | Med | Low | Same SSH/key/least-priv building blocks; fewer wrong-order mistakes for new operators |
| **3** | **Host stats + healthcheck + allowlisted commands** | Med | Med | Needs clear **command allowlist**, RBAC, audit, rate limits — not a free shell |
| **4** | **Bootstrap scripts + DNS handoff** (hostname, PiHerder user, Pi-hole A) | Med–high | Med | Builds on least-priv + Network/Pi-hole; “first boot report DHCP IP” needs a callback design |
| **5** | **Web SSH client (key injection)** | High | **High** | Browser ↔ PTY bridge is a privileged attack surface; ship only with hard security bar (below) |

### 1 — Docker bulk service control

| Aspect | Direction |
|--------|-----------|
| **Scope (v1)** | Per **compose project**: Stop all / Start all / Restart all (map to `docker compose stop|start|restart` or service-level batch) |
| **Scope (later)** | Multi-project multi-select on host Docker page; optional fleet-wide “restart all *X*” only with strong confirm |
| **UX** | Confirm modal (list services); run as **Job** with live log; exclusive with other stack mutations on that host if needed |
| **Not** | Unconditional `docker kill` across the whole host without project context |

### 2 — Host stats, healthcheck, run command

| Aspect | Direction |
|--------|-----------|
| **Stats** | Extend host status snapshot: load, memory, disk, uptime, temperature (where available), reboot-pending — **cached**, not continuous SSH poll on every page open |
| **Healthcheck** | Operator-defined or built-in probes (e.g. “can resolve DNS”, “docker ps exits 0”) stored per host; schedule optional |
| **Run command** | **Allowlist only** (or template commands with args), operator+ role, preview → confirm → audit + job log. **No** arbitrary root shell from the UI in the first cut |
| **Why not free shell here** | Free shell belongs in the web SSH item (if ever); stats/commands stay structured so viewers never get a prompt |

### 3 — Web-based SSH client (credential injection)

| Aspect | Direction |
|--------|-----------|
| **UX** | xterm.js (or similar) in the browser → authenticated WebSocket → PiHerder server opens SSH with the **stored host key** (never send the private key to the browser) |
| **Auth model** | Session must be **operator/admin**; prefer **step-up 2FA** (or force-2FA policy); optional “console session” time limit; idle disconnect |
| **Injection** | Server-side only: decrypt key in worker/web process memory for that PTY session; browser never sees PEM |
| **Audit** | `ssh_console_open` / `ssh_console_close` (+ client IP, duration); optional command logging is **hard** (interactive) — document limitations |
| **Threats** | XSS → terminal takeover; shared admin sessions; browser extensions; long-lived websockets; herder host becomes jump box |
| **Mitigations (ship bar)** | CSP + trusted TLS; short-lived console tickets; concurrent / idle / max limits (Settings → Console); no console for **viewer**; kill switch env `PIHERDER_SSH_CONSOLE=false`; never log key material |
| **Stance** | **Under consideration** — attractive for tablets/homelab, but **not** a 1.0 requirement. Prefer landing 1–4 first. |

### 4 — Wizard-driven host onboarding

Turn today’s multi-surface flow into one guided path:

1. Identity (name, address/port, SSH user)  
2. Trust (generate/upload key, optional bootstrap password)  
3. Connect & deploy key  
4. Least-priv / Docker base dir / ACL (Debian/Pi OS path)  
5. Feature flags (Backups / OS / Docker)  
6. Optional schedules (checks only by default)  
7. Optional Network (FQDN, manage A on Pi-holes)  
8. Summary + “first jobs” CTAs (test backup, update check)

Reuse existing SSH access actions; the wizard is **orchestration + progress**, not a second implementation.

### 5 — Bootstrap / first boot (scripts + DNS)

| Layer | Direction |
|-------|-----------|
| **A — Offline scripts (near-term)** | Downloadable / copyable scripts from the wizard: create `piherder` user, authorized_keys, sudoers, docker group, optional hostname set — same spirit as today’s least-priv + cleanup scripts, but **pre-join** |
| **B — Network identity** | Operator enters desired **hostname** + optional static IP notes; PiHerder can apply hostname over SSH after first connect; static IP remains **document + script**, not full network-manager product |
| **C — DNS** | After connect (or after operator confirms IP): create/update **Pi-hole A** via existing fan-out when “Manage A” is on — already close to today’s Host DNS |
| **D — First-boot callback (later)** | Image/cloud-init that phones home to PiHerder (“I booted; DHCP gave me *x.x.x.x*”) — needs enrollment token, one-time code, or mTLS; **do not** accept anonymous host registration on the open internet |
| **E — Full imaging** | cloud-init / Raspberry Pi Imager integration, inventory export for Ansible — stays **Horizon 3** alignment |

**Open design questions (resolve before building D/E):**

- Enrollment secret: per-host one-time token vs shared fleet join key?  
- Who owns DHCP (router only vs PiHerder-suggested static)?  
- Does first boot create the server row, or only report IP for a pre-created row?  
- How does this interact with HAOS / non-Debian (script matrix)?

### Explicit non-goals (for this horizon)

- Replacing Uptime Kuma for continuous monitoring  
- Full remote desktop / VNC  
- Agent-based management (PiHerder remains **SSH-first**)  
- Shipping web SSH without step-up + audit + kill switch  

### Links to existing code / docs

| Today | Leverages |
|-------|-----------|
| Server bulk OS/container/backup | Pattern for Docker bulk confirm + Jobs |
| Host status system-info snapshot | Seed for richer stats |
| Least-priv + cleanup scripts | Seed for bootstrap scripts |
| Network maps + Pi-hole A fan-out | DNS after onboard |
| H3 Ansible / cloud-init | First-boot callback / imaging |

---

## Horizon 3 — Deeper ecosystem

| Area | Direction |
|------|-----------|
| Home Assistant | **0.9 path 1 done (HAOS/S2 over SSH)** — [FEATURE_PLAN_HOME_ASSISTANT.md](FEATURE_PLAN_HOME_ASSISTANT.md). **v1.6 shipped:** HACS [piherder-ha](https://github.com/bjorngluck/piherder-ha) **0.2.4** (Visit = host page; Lovelace fleet card; Slice 1b disk/container/service sensors). **v1.7 HA-cards landed** as plugin **0.3.0**: host, updates, and resources cards; confirm writes including `host_reboot`. Operator signed 2026-09-27. The cards are plain, and the 24-hour chart does not draw. **v1.8.0 shipped** with MCP job types, the Google Drive copy, and plugin **0.4.4** (walk and pictures on **0.4.3**): one card, click-through history, and start, stop, restart, or update of one compose service. The job-finished bus event is on that plugin. **v1.9.0 shipped:** plugin **0.5.0** adds Move, fleet-jail Files, and stop project, poll-only. Published MCP adapter **0.3.1** accepts the four one-service jobs. Operator QA signed 2026-10-02. **v1.10.0** code freeze 2026-10-05: NAS **Copy now**, OneDrive, the herder self-backup copy, and browser sign-in are signed. Screenshots are wired. Package **1.10.0**. Plugin stays **0.5.0**. See [PLAN_v1.10.0.md](PLAN_v1.10.0.md). The card stays a separate HACS repo. API tokens already work ([API.md](API.md)). Operator: [wiki](../wiki/integrations/home-assistant.md). |
| Plugin hooks | Prefer REST + n8n over arbitrary code on the herder host |
| Ansible / cloud-init | Inventory export + first-boot snippets for new Pis — **overlaps H2.75 bootstrap D/E**; keep imaging depth here |
| **Advanced secrets** | Explore beyond locked `.env`: Swarm/file permissions hardening, sealed host store for offline recreate, optional vault — never require PiHerder for normal container restart |
| Optional AI | OpenAI-compatible BYO (cloud or private LLM); **off by default**; never send private keys; Frigate vision stays on Frigate / AI Hat |
| **Topology plugins** | Optional export to graph tools (e.g. Mermaid, Graphviz DOT, or browser libraries like Cytoscape.js / vis-network) for large fleets — keep core views offline-first CSS/SVG |
| **Custom theme / branding** | **v1.5 Discover written.** Thin slice = wordmark + one accent + hide Catalog. **Not** a theme engine. Brand-1 and Brand-2 landed on `v1.7.0-dev`. [PLAN_v1.7.0.md](PLAN_v1.7.0.md). |

---

## Community & awareness (parallel)

| Channel | Role |
|---------|------|
| GitHub Issues | Bugs, features, template proposals |
| GitHub Discussions | Q&A, show-and-tell |
| Discord | Real-time help (link from README when live) |
| SECURITY.md | Vulnerability reporting |
| Project website | Story, clickthrough, professional context (when published) |

---

## Architecture (target)

```mermaid
flowchart TB
  subgraph Compose["Docker Compose (supported)"]
    UI[Web UI]
    Core[Fleet core]
    Workers[Celery worker(s)]
    DB[(PostgreSQL)]
    Redis[(Redis)]
    Caddy[Caddy TLS]
  end

  subgraph Future["Future topologies — under consideration only"]
    K8s[Kubernetes]
    Bare[Local / bare install]
  end

  subgraph Product["Product layers (H1+)"]
    Reg[Integration registry]
    Tpl[Template engine]
    API[Token REST API]
    AIOpt[Optional AI]
  end

  Fleet[Linux / Pi hosts]
  UK[Uptime Kuma]
  GF[Grafana]
  NPM[Nginx Proxy Manager]
  HA[Home Assistant]
  N8N[n8n]
  LLM[OpenAI-compatible LLM]

  Caddy --> UI
  UI --> Core
  Core --> DB
  Core --> Redis
  Workers --> DB
  Workers --> Redis
  Workers -->|SSH + rsync/docker/apt| Fleet
  Core -->|SSH onboard + dep check| Fleet
  UI --> Reg
  UI --> Tpl
  Reg -->|status| UK
  Reg -->|deep links| GF
  Tpl -->|optional provision| UK
  Tpl -->|optional provision| NPM
  API --> HA
  API --> N8N
  AIOpt -.->|optional| LLM
  Compose -.->|not committed| Future
```

---

## Decisions (locked unless reversed)

| Topic | Choice |
|-------|--------|
| Core vs integration | Integrations optional |
| Provisioning | Preview → confirm → audit |
| Automation glue | Prefer n8n + REST over embedding every vendor |
| AI | BYO OpenAI-compatible; off by default |
| Vision / Frigate LLM | Link only; not core PiHerder |
| Templates | DB metadata + files under `DATA_ROOT` |
| Multi-tenant orgs | Deferred |
| **Deployment** | **Docker Compose is the supported architecture** |
| **Kubernetes / bare install** | **Under consideration only** — not promised in H0–H2 |
| **Multi-worker** | Done — per-server Redis mutex + `CELERY_CONCURRENCY`; not a v0.2.0 ship blocker |
| **Host dep / stack health** | Done (v0.2.x): host deps → Status tab → multi-worker |
| **Host lifecycle H2.75** | P1 done (0.6); **P2 wizard product-done (0.7)**, [PLAN_v0.7.0.md](archive/v0/PLAN_v0.7.0.md); **P3 capacity in RC3**, [PLAN_v0.8.0.md](archive/v0/PLAN_v0.8.0.md) · [FEATURE_PLAN_HOST_LIFECYCLE.md](FEATURE_PLAN_HOST_LIFECYCLE.md); web SSH (P5) last |
| **Web SSH console** | Server-side key only; step-up 2FA; kill switch; not a 1.0 requirement |
| **First-boot join** | No anonymous host registration; enrollment token required if built |

---

## Success criteria

An operator can:

1. Install PiHerder from a published image in under ~15 minutes with trusted TLS (Compose) — **done at v0.5.0** (`bjorngluck/piherder:latest`).  
2. See PiHerder **stack** health (web/db/redis/worker) and fleet host readiness (remote tools for enabled features) — **done** (H0.5).  
3. See fleet health and jump to Grafana / Uptime Kuma for detail — **done** (H1).  
4. Onboard a service from a template with monitoring, DNS, and TLS/proxy steps — foundation **done** (v0.4.0); polish + restore **v0.5.0**.  
5. Automate via n8n + token API (and later HA) — post-RC / parallel.  
6. Optionally use a private LLM for summaries — never required; post-RC.  
7. Find help on Discord / GitHub and the project website / story page — parallel.
