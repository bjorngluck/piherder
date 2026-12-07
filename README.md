# PiHerder

**Self-hosted control plane for the Pis and Linux boxes you already SSH into. Backups, patching, Compose, and an audit trail. Secrets in the database are encrypted. The master key stays on your disk.**

![PiHerder Logo](app/static/images/piherder-logo.png)

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Python 3.12+](https://img.shields.io/badge/python-3.12+-blue.svg)](https://www.python.org/downloads/)
[![Release](https://img.shields.io/badge/release-v1.15.0-green.svg)](docs/RELEASE_v1.15.0.md)
[![HA plugin](https://img.shields.io/badge/HA%20plugin-v0.5.4-green.svg)](https://github.com/bjorngluck/piherder-ha/releases/tag/v0.5.4)
[![MCP](https://img.shields.io/badge/MCP-v0.4.4-blue.svg)](https://github.com/bjorngluck/piherder-mcp/releases/tag/v0.4.4)
[![Docker Hub](https://img.shields.io/badge/docker-bjorngluck%2Fpiherder-blue.svg)](https://hub.docker.com/r/bjorngluck/piherder)
[![Docs](https://img.shields.io/badge/docs-wiki-red.svg)](https://piherder-docs.hacknow.info/)
[![Demo](https://img.shields.io/badge/demo-view--only-orange.svg)](https://piherder-demo.hacknow.info)
[![Sponsor](https://img.shields.io/badge/Sponsor-%231EAEDB?logo=githubsponsors&logoColor=fff&style=flat)](https://github.com/sponsors/bjorngluck)

PiHerder is the web UI that replaced a pile of fleet scripts: backups, patching, Compose, and a log of who did what. Secrets in the database are Fernet-encrypted. `PIHERDER_MASTER_KEY` stays in your host `.env`.

## What you can do

- Add hosts over SSH. Private keys are encrypted at rest.
- Schedule backups, apt updates, and container image checks. An HAOS host uses the `ha` CLI.
- Browse Compose projects, edit a stack, and move a project to another host.
- Discover addresses on the LAN, map DNS and paths, and watch Pi-hole, Nginx Proxy Manager, Grafana, Uptime Kuma, or a public SiteWatcher status page.
- Sign in with a password, TOTP, a passkey, or SSO. Web SSH and the jailed file browser stay off until you turn them on.
- Give Home Assistant or an agent a token. The plugin is a separate HACS install, **[0.5.4](https://github.com/bjorngluck/piherder-ha/releases/tag/v0.5.4)**, and it is not inside this image. The published MCP adapter is **[0.4.4](https://github.com/bjorngluck/piherder-mcp/releases/tag/v0.4.4)** and does not list volume prune. The unreleased **0.4.5** line lists `prune_volumes` and is not tagged.

## Install

Full steps: **[Getting started](https://piherder-docs.hacknow.info/getting-started/install/)**.

1. Copy `.env.example` to `.env` and set `PIHERDER_MASTER_KEY`.
2. `docker compose up -d` pulls `bjorngluck/piherder:latest`.
3. Register the first admin and add a server.

This release is **1.15.0**. Image tags are `1.15.0`, `1.15`, and `latest`. Manifest `sha256:078ff16f8fae36add935efb67dfa692a4e72d05542e95cd6d62f741d99a52e2a`. Pin `1.14.0` stays that release.

## Docs

- Operator wiki: [piherder-docs.hacknow.info](https://piherder-docs.hacknow.info/)
- Release notes: [v1.15.0](docs/RELEASE_v1.15.0.md). Older notes are listed in [docs/README.md](docs/README.md).
- API: [docs/API.md](docs/API.md) · Admin: [docs/ADMIN.md](docs/ADMIN.md)

## Demo

[piherder-demo.hacknow.info](https://piherder-demo.hacknow.info) is a view-only fleet. The shared login is on the [demo page](https://piherder-docs.hacknow.info/operations/demo-site/).

## Contributing

Issues and pull requests are welcome. See [CONTRIBUTING.md](CONTRIBUTING.md). If PiHerder is useful, you can [sponsor the work](https://github.com/sponsors/bjorngluck).

FastAPI, SQLModel, PostgreSQL, Paramiko, and Celery. The built image does not load a CDN.

MIT. See [LICENSE](LICENSE).
