# Contributing to PiHerder

Thanks for your interest in PiHerder! The project is maintained by **Bjorn Gluck** as the primary owner and approver, but contributions are very welcome now that it is open source.

## How collaboration works

| You can | Maintainer |
|---------|------------|
| Open **Issues** (bugs, features, questions) | Triages, labels, prioritizes |
| Discuss in Issues / Discussions | Decides roadmap fit |
| Open **Pull Requests** | Reviews, requests changes, merges or closes |
| Fork and experiment | Fully encouraged under [MIT License](LICENSE) |

**Only the maintainer merges to `main`** and cuts releases. Opening a PR is a proposal.

Work that is not a pull request goes on the current `v*-dev` branch, never on `main`. [docs/PLAN_v1.16.0.md](docs/PLAN_v1.16.0.md) is the open train. [docs/PLAN_v1.15.0.md](docs/PLAN_v1.15.0.md) shipped. [docs/PLAN_v2.0.0.md](docs/PLAN_v2.0.0.md) is a draft. Older trains are `docs/PLAN_v*.md`.

## License

All contributions are offered under the **[MIT License](LICENSE)**. By submitting a PR you confirm you have the right to contribute the code and agree it may be distributed under the MIT license.

## Getting Started

- Read the [README](README.md) and [SPEC.md](SPEC.md) for project goals and design principles.
- This release: **[v1.15.0](docs/RELEASE_v1.15.0.md)**. Package **1.15.0**. Image tags `1.15.0` / `1.15` / `latest` are `sha256:078ff16f8fae36add935efb67dfa692a4e72d05542e95cd6d62f741d99a52e2a`. Pin `1.14.0` stays that release. Plugin **[0.5.4](https://github.com/bjorngluck/piherder-ha/releases/tag/v0.5.4)**. Adapter **[0.4.4](https://github.com/bjorngluck/piherder-mcp/releases/tag/v0.4.4)**. Older notes are listed in [docs/README.md](docs/README.md).
- Look for issues tagged `good first issue` or `help wanted`.

## Running tests

The unit suite is isolated from a PiHerder instance on the same machine. `tests/conftest.py` points the database, the settings directory, and the Celery broker at throwaway test targets before the app is imported, and it does not start the scheduler. A session guard refuses to run if `DATABASE_URL`, `CELERY_BROKER_URL`, or `DATA_ROOT` is not one of the exact targets that file sets. A name such as `latest` is not a test target. You can run `pytest` on a host that also runs PiHerder.

## Documentation

Operator docs live in **`wiki/`** (MkDocs → [operator docs](https://piherder-docs.hacknow.info/)). Maintainer release notes live in **`docs/RELEASE_v*.md`**.

**Strategy (summary):**

| Do | Don’t |
|----|--------|
| Update the **existing** wiki page when a feature ships | Fork a full wiki per minor version |
| Prefer **same PR** as the code for operator-facing changes | Leave docs for “later” on UX/API changes |
| Note *Available from **vX.Y.Z*** only where versions differ | Invent parallel guides for every release |
| Put upgrade/breaking narrative in **RELEASE** notes at tag time | Put full PLAN/SPEC checklists in the operator nav |

Full conventions, screenshot workflow, and **v1.0.0 docs freeze** expectations:  
[wiki/developers/contributing-docs.md](wiki/developers/contributing-docs.md) (also on the live docs site under **Developers → Contributing docs**).

## Issues

**Good issues include:**
- Clear title and description
- Expected vs actual behavior
- Version / commit / environment details
- Steps to reproduce
- Relevant logs (redact secrets: master key, tokens, private keys)

Security issues: see [SECURITY.md](SECURITY.md) — do not open public issues for vulnerabilities.

Feature requests are welcome and will be considered against the roadmap.

## Opening a version pull request

Version pull requests are maintainer-only. The steps for opening one are in [AGENTS.md](AGENTS.md).

## Pull Requests

1. Fork the repo and create a branch from the current `v*-dev` branch. Do not open that work against `main`. The plan files under `docs/PLAN_*.md` say what the train includes.
2. Prefer small, focused PRs.
3. Include a clear description of what and why; link related issues.
4. Update tests and **documentation** where relevant (wiki + RELEASE notes for user-visible change).
5. Run unit `pytest` locally or via CI. Playwright E2E: `./scripts/e2e-up.sh` then `pytest e2e -q` — see [e2e/README.md](e2e/README.md). For wiki edits run `mkdocs build --strict` when you can. New Tailwind **utility** classes in templates: `bash scripts/build-tailwind.sh` and commit `app/static/css/tailwind.css`.
6. Be responsive to review comments.

### Dependencies

Dependency versions are locked for reproducible builds. After changes:
- Run `./scripts/refresh-lockfiles.sh` (requires [uv](https://docs.astral.sh/uv/))
- Commit all updated lock files.

### What we look for
- Fits project scope and principles (auditable actions, encrypted secrets, Compose-first, etc.)
- Clean code, tests for new behavior, updated docs
- No unnecessary dependency changes without discussion

## Questions & Community

Open an Issue (or use Discussions when enabled).

If you want to fund development and the public demo instead of (or as well as) contributing code: [GitHub Sponsors](https://github.com/sponsors/bjorngluck) or [Buy me a coffee](https://www.buymeacoffee.com/bjorngluck). Operator wiki: [Support the project](wiki/support.md).

Thank you for helping make PiHerder better!
