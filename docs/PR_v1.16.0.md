# PR: v1.16.0-dev → main

**Title:** `v1.16.0: gate volume deletes and prepare the 1.x line for 2.0`

**Base:** `main` · **Head:** `v1.16.0-dev` · [QA_v1.16.0.md](QA_v1.16.0.md): written 2026-12-07. Walks are not signed.

**State:** Draft until the QA gates are signed. Package stays **1.15.0**. About stays **1.15.0**. Notes are not written. No tag. No Hub publish. The public demo stays on **1.15.0**.

Design: [PLAN_v1.16.0.md](PLAN_v1.16.0.md). Maintainer ticks: [QA_v1.16.0.md](QA_v1.16.0.md). Screenshot list: [v1.16 pack](../wiki/assets/screenshots/README.md#v116--pack-status). Example frames wired 2026-12-07.

## Summary

- Unused-volume delete needs `destructive` and `approval_skip`. Without `approval_skip`, the caller gets a job id and a person approves it on the Jobs page. The old synchronous call still works and warns that 2.0 returns a job id.
- Command audit masks more pasted secrets. The optional scheduler can hold the schedule. Catalog can show a public SiteWatcher page. A token cannot be wider than the person who owns it.
- Adapter **0.4.5** on [piherder-mcp#10](https://github.com/bjorngluck/piherder-mcp/pull/10) lists `prune_volumes` and is not tagged. Published adapter **0.4.4** does not list it.

## Test plan

- [ ] Unit suite on sqlite, including `tests/test_*_v116.py`. CI `--cov-fail-under` is **90**
- [ ] Postgres migration job upgrades to head and downgrades to base
- [ ] `mkdocs build --strict`
- [ ] Walk [QA_v1.16.0.md](QA_v1.16.0.md), including the 1.15 regression
- [ ] `python3 scripts/check_release_sync.py` before any tag. Companions stay plugin **0.5.4** and adapter **0.4.4** until those repos move

## Ship steps

No new Alembic revision on this train. Recreate **web** and **celery-worker** when this ships. Start profile `scheduler` only when `PIHERDER_SCHEDULER_EXTERNAL=true`. About says **1.15.0** until freeze.

- [ ] QA boxes signed in [QA_v1.16.0.md](QA_v1.16.0.md)
- [x] Example frames wired. Confirm them on a rebuilt web before sign-off. Frames do not show the footer
- [ ] End-user notes (`RELEASE_v1.16.0.md`) leave draft status
- [ ] Version pull request opened from this file
- [ ] Merge to `main`
- [ ] Tag `v1.16.0` and publish the image (`1.16.0`, `1.16`, `latest`). Pin `1.15.0` stays that release
- [ ] Public demo, only when asked
