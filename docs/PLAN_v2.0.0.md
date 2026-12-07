# PiHerder 2.0.0 plan (draft)

Status: draft, owner sign-off pending. 1.x stays single-node first class. Breaking changes land only here.

## Principles
- Subtract before adding. No plugin framework, no Celery beat, no second scheduler, no multi-tenant, no k8s operator.
- Every breaking change has a 1.x deprecation warning one release earlier.
- Fail closed: locks, migrations, readiness.

## Architecture changes
1. **Control plane split.** Move the scheduler out of the web process into a `scheduler` service with a Redis leader lock (one active). Web becomes stateless and can run N replicas. Hosted MCP stays in web. Per-process counters go away. The scheduler exposes its own /metrics with a piherder_scheduler_leader gauge (1 on the active node); alert when the sum is not exactly 1 for 5m. Claim and renew become one Lua compare-and-set. The 1.16 lock is get-then-set, and web can still fire for one 5 second tick after the scheduler takes over. That stays acceptable while the scheduler is optional.
2. **One job model.** Every long or destructive operation (prune, build cache, bootstrap, restore, updates) runs as a job: pending, running, succeeded, failed, cancelled. Idempotency key per request, fail-closed host lock. API v2 returns a job id; v1 keeps its synchronous contract until removed.
3. **Server-side approval.** Destructive agent actions create a proposal that a human approves in the UI. Replaces the `confirm` flag. Tokens with the destructive scope (from #71) may skip approval only when the owner opts in per token.
4. **RBAC.** Users and roles (owner, operator, viewer). Tokens belong to a user; scopes stay as the token ceiling.
5. **API v2 and MCP v2.** Versioned `/api/v2`, OpenAPI as the contract, MCP tool schemas generated from it. v1 stays through 1.16, with deprecation warnings. Whether v1 is removed or stays read-only is an open question for 2.0.
6. **Data.** Postgres only outside tests. New squashed baseline (no `create_all` in a revision). Every migration ships with a tested downgrade; CI runs upgrade and downgrade on Postgres.
7. **Self-backup.** Backup and restore of PiHerder itself (DB, encryption key, config) as a feature with a tested drill.
8. **Themes and layout.** CSS variables or a token file only. Strict CSP stays; no user-supplied JS, HTML or remote fonts. Per-user layout prefs (needs RBAC users).

## Owned by other lanes (tracked here, specified there)
- Observability: OpenTelemetry traces web to celery to SSH, correlation id, JSON logs, per-host status with duration, SLO burn alerts.
- Security: signed images, SBOM and provenance, tamper-evident audit, non-root nmap worker. Post-quantum ciphers are specified below.

## Post-quantum ciphers

Investigate, then migrate the ciphers PiHerder chooses. Hybrid key agreement comes first, so a recorded SSH or TLS session cannot be opened later. Do not require a post-quantum-only handshake. A peer that cannot do a hybrid stays on a classical algorithm and is recorded. ML-DSA certificates and post-quantum SSH host keys wait. They limit future impersonation. They do not protect a session that was already recorded.

What the tree does today:

- Jobs, the console, SFTP, and key deploy use Paramiko 5.0.0 (`app/services/ssh.py`). That release has no post-quantum key exchange. Paramiko 5.1.0 adds `mlkem768x25519-sha256` and prefers it when `cryptography` can see ML-KEM. Official wheels bundle that. The bookworm system OpenSSL does not. A version bump has to be checked on the image, not assumed from the system library.
- Backups and other `ssh` subprocesses use the image `openssh-client` (`rsync_e_command` does not set `KexAlgorithms`). Debian bookworm's OpenSSH 9.2 already prefers `sntrup761x25519-sha512@openssh.com` when the server offers it. `mlkem768x25519-sha256` needs OpenSSH 9.9 or newer and is the default in OpenSSH 10.0.
- New fleet keys are RSA 4096. Uploaded keys may be Ed25519 or ECDSA. Those are authentication keys. A later quantum computer can forge them. It cannot decrypt a session whose key agreement was hybrid.
- Public HTTPS is Caddy with the operator's certificate (`Caddyfile` does not set `curves`). Confirm the pinned `caddy:2` image offers `X25519MLKEM768`, and leave the classical groups in place. Certificate signatures stay whatever the operator's CA issued.
- Outbound HTTPS and SMTP TLS use Python's `ssl` module, which is the image OpenSSL (bookworm 3.0). That stack does not offer a hybrid group. OAuth, webhooks, and integrations stay classical until the interpreter is built against OpenSSL 3.5 or newer.
- Secrets in Postgres are Fernet, AES-128-CBC plus HMAC-SHA256, under `PIHERDER_MASTER_KEY` (`app/security/encryption.py`). That covers SSH keys and passwords, TOTP, integration and template secrets, certificate PEMs, the VAPID private key, console transcripts, and backup tokens. AES-128 is the gap. HMAC-SHA256 and session JWTs (HS256) are already symmetric. Postgres 16 and Redis 7 on the compose network have no TLS, and the volume is not encrypted. PiHerder does not encrypt the whole database.

2.0 work, in this order:

1. Prefer a hybrid key exchange in Paramiko, after confirming the installed `cryptography` wheel exposes ML-KEM. Keep classical fallback. Prefer the same hybrid in the OpenSSH client once that client is new enough, and do not disable the sntrup hybrid the bookworm client already uses.
2. Confirm Caddy negotiates `X25519MLKEM768` with clients that offer it. Move outbound TLS onto a stack that can do the same hybrid. Keep classical fallback for older clients and older hosts.
3. Replace Fernet with a versioned AES-256-GCM envelope. Read old ciphertext. Re-encrypt. Self-backup and restore keep the same operator-held key. Do not add database-wide encryption, and do not treat compose-network TLS as the post-quantum fix.

Operator migration stays in place. An upgrade does not rotate `PIHERDER_MASTER_KEY`, does not replace fleet SSH keys or pinned host keys, and does not require a new TLS certificate. Old Fernet rows still decrypt. New secrets use the new envelope. Rewriting existing rows is a resumable job that runs only after a self-backup, and a partial rewrite still leaves every row readable. The previous image can restore a backup taken before that rewrite. Fernet read stays for the release that introduces the new envelope, so a rollback does not strand secrets. A host that only offers a classical key exchange still connects. The connection is visible. Refusing those hosts would drop older images, which this product still manages.

## Upgrade path
1.15 shipped as hardening. Voted 2026-12-06 in [PLAN_v1.16.0.md](PLAN_v1.16.0.md): 1.16 warns on the v1 contracts 2.0 will change, puts new destructive paths on the job model, and can run the scheduler as an optional service. `/api/v2` waits for 2.0. piherder-ha and piherder-mcp do not move to `/api/v2` on this train. Upgrading to 2.0 requires the last 1.x first. This file stays a draft.

## Open questions for the owner
- Ship a 1.16 bridge release, or go straight from 1.15 to 2.0? Answered 2026-12-06. 1.16 is the preparation train. `/api/v2` stays in this draft.
- Is multi-user RBAC wanted for a homelab, or is owner plus scoped tokens enough? 1.16 Discover is a roles slice only.
- Remove v1 API in 2.0, or keep it read-only for one more major?
- Post-quantum SSH and TLS stay hybrid with fallback. See the section above. Forcing a post-quantum-only handshake is out.
