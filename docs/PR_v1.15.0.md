# PR: v1.15.0-dev → main

**Title:** `v1.15.0: keep the app up, alert on a quiet host, and harden boot`

**Base:** `main` · **Head:** `v1.15.0-dev` · [QA_v1.15.0.md](QA_v1.15.0.md): signed 2026-12-06, including screenshots and the 1.14 regression.

**State:** Merged [#101](https://github.com/bjorngluck/piherder/pull/101). Tag **v1.15.0**. Code freeze was set 2026-11-08. Notes are [RELEASE_v1.15.0.md](RELEASE_v1.15.0.md). Package **1.15.0**. Image tags `1.15.0`, `1.15`, and `latest` are `sha256:078ff16f8fae36add935efb67dfa692a4e72d05542e95cd6d62f741d99a52e2a`. Pin `1.14.0` stays that release.

QA is signed. The pull request is merged. The tag, the GitHub Release, and the Hub image are published. The public demo is updated only when asked.

Design: [PLAN_v1.15.0.md](PLAN_v1.15.0.md). Maintainer ticks: [QA_v1.15.0.md](QA_v1.15.0.md). Notes: [RELEASE_v1.15.0.md](RELEASE_v1.15.0.md). Screenshot list: [v1.15 pack](../wiki/assets/screenshots/README.md#v115--pack-status). Wired 2026-12-06.

## Test plan

- [ ] Unit suite on sqlite. CI `--cov-fail-under` is **90**. Lock init failure, shared broker URL, Move lock errors, log redaction, `/ready` Redis URLs, and the stock Caddy peer are in that suite
- [ ] Postgres migration job upgrades to head and downgrades to base
- [ ] `mkdocs build --strict`
- [x] Walk [QA_v1.15.0.md](QA_v1.15.0.md), including the 1.14 regression
- [ ] `python3 scripts/check_release_sync.py` before the tag. Companions stay plugin **0.5.4** and adapter **0.4.4** until those repos move

## Ship steps

Alembic `054_job_audit_indexes` is in the tree. Do not apply it while the **1.14.0** image is still serving the database. Recreate **web**, **celery-worker**, and **celery-worker-nmap** when this ships. About says **1.15.0**.

- [x] QA boxes signed in [QA_v1.15.0.md](QA_v1.15.0.md)
- [x] Screenshots captured and wired. Frames do not show the footer
- [x] End-user notes (`RELEASE_v1.15.0.md`) leave draft status
- [x] Version pull request opened from this file. Merged
- [x] Merge to `main`
- [x] Tag `v1.15.0` and publish the image (`1.15.0`, `1.15`, `latest`). Manifest `sha256:078ff16f8fae36add935efb67dfa692a4e72d05542e95cd6d62f741d99a52e2a`. Pin `1.14.0` stays that release
- [ ] Public demo, only when asked
