"""API token create / hash / verify for /api/v1 automation.

Admin-managed, instance-wide automation tokens (not personal PATs).

Scopes
------
Capability:
  read   — GET fleet / jobs / meta
  jobs   — POST job triggers
  edit   — PATCH server feature flags (and future config writes)
  files  — Host Files (fleet identity only; list/get/put/mkdir/rename/delete)
  admin  - GET users, API tokens, and the audit log. Not included in read.

Feature allowlist (optional; if none listed, all features allowed):
  feature:backup — backup / retention jobs + toggle backup feature
  feature:os     — OS patch / OS update check + toggle os_patch
  feature:docker — container patch / container update check + toggle docker
"""
from __future__ import annotations

import hashlib
import ipaddress
import json
import secrets
from datetime import datetime, timedelta, timezone
from typing import Iterable, Optional

from sqlmodel import Session, select

from ..models import ApiToken, User

TOKEN_PREFIX = "ph_"
TOKEN_BYTES = 32

# Capability scopes
SCOPE_READ = "read"
SCOPE_JOBS = "jobs"
SCOPE_EDIT = "edit"
SCOPE_FILES = "files"
SCOPE_ADMIN = "admin"
SCOPE_DESTRUCTIVE = "destructive"
SCOPE_APPROVAL_SKIP = "approval_skip"
CAPABILITY_SCOPES = frozenset(
    {
        SCOPE_READ,
        SCOPE_JOBS,
        SCOPE_EDIT,
        SCOPE_FILES,
        SCOPE_ADMIN,
        SCOPE_DESTRUCTIVE,
        SCOPE_APPROVAL_SKIP,
    }
)

# Feature scopes (restrict which server features a token may act on)
FEATURE_BACKUP = "feature:backup"
FEATURE_OS = "feature:os"
FEATURE_DOCKER = "feature:docker"
FEATURE_SCOPES = frozenset({FEATURE_BACKUP, FEATURE_OS, FEATURE_DOCKER})

VALID_SCOPES = CAPABILITY_SCOPES | FEATURE_SCOPES
DEFAULT_SCOPES = (SCOPE_READ, SCOPE_JOBS)

# MCP agent mint preset (Settings UI): least privilege starts at read-only
MCP_DEFAULT_SCOPES = (SCOPE_READ,)
MCP_NAME_PREFIX = "mcp-"
EXPIRES_PRESETS = frozenset({"none", "30d", "90d", "custom"})
MCP_SNIPPET_PLACEHOLDER_URL = "https://piherder.example.com"
# Hosted Streamable HTTP MCP on this herder (same origin as the web UI).
MCP_HTTP_PATH = "/mcp"

# Map job types → feature key used in feature:* scopes and server flags
JOB_FEATURE_KEY = {
    "backup": "backup",
    "retention": "backup",
    "os_patch": "os",
    "os_update_check": "os",
    "host_reboot": "os",
    "container_patch": "docker",
    "container_update_check": "docker",
    "container_start": "docker",
    "container_stop": "docker",
    "container_restart": "docker",
    "container_redeploy": "docker",
    "docker_stack_check": "docker",
    "docker_stack_deploy": "docker",
    "docker_stack_stop": "docker",
    "docker_stack_start": "docker",
    "docker_stack_restart": "docker",
    "template_deploy": "docker",
    "template_redeploy": "docker",
}

FEATURE_SCOPE_BY_KEY = {
    "backup": FEATURE_BACKUP,
    "os": FEATURE_OS,
    "docker": FEATURE_DOCKER,
}

# Server model attribute / public API feature key → human label
SERVER_FEATURE_ATTR = {
    "backup": "backup_enabled",
    "os": "os_patch_enabled",
    "docker": "container_patch_enabled",
}
SERVER_FEATURE_LABEL = {
    "backup": "Backups",
    "os": "OS patch",
    "docker": "Docker / containers",
}

SCOPE_HELP = {
    SCOPE_READ: "List servers, jobs, and API meta (GET)",
    SCOPE_JOBS: "Trigger backup / patch / update-check jobs (POST)",
    SCOPE_EDIT: "Change server feature flags (PATCH)",
    SCOPE_FILES: "Host Files list / download / upload / mkdir / rename / delete (fleet identity only)",
    SCOPE_ADMIN: "Read users, API tokens, and the audit log (GET). Not included in read.",
    SCOPE_DESTRUCTIVE: (
        "Allow unused-volume deletes. Not included in edit. A dry run stays on edit."
    ),
    SCOPE_APPROVAL_SKIP: (
        "Delete immediately when confirm is true. "
        "Not included in destructive. Without this, a person approves a job first."
    ),
    FEATURE_BACKUP: "Limit jobs/edits to the Backups feature",
    FEATURE_OS: "Limit jobs/edits to the OS patch feature",
    FEATURE_DOCKER: "Limit jobs/edits to Docker / containers feature",
}


def normalize_scopes(scopes: Iterable[str] | str | None) -> list[str]:
    if scopes is None:
        raw = list(DEFAULT_SCOPES)
    elif isinstance(scopes, str):
        raw = [s.strip().lower() for s in scopes.replace(" ", "").split(",") if s.strip()]
    else:
        raw = [str(s).strip().lower() for s in scopes if str(s).strip()]
    out = sorted({s for s in raw if s in VALID_SCOPES})
    # Always require at least one capability scope; default read if only feature:* given
    caps = [s for s in out if s in CAPABILITY_SCOPES]
    if not caps:
        out = sorted(set(out) | {SCOPE_READ})
    return out


def scopes_csv(scopes: Iterable[str] | str | None) -> str:
    return ",".join(normalize_scopes(scopes))


class ScopeExceedsRole(ValueError):
    """Requested scopes are wider than the owning person's role."""


# admin is the owner role until 2.0 stores the name owner.
# approval_skip and admin stay with the owner. Operators already run fleet
# jobs, including a confirmed volume delete, so destructive is in their ceiling.
# feature:* only narrows a token.
_OWNER_SCOPE_CEILING = VALID_SCOPES
_OPERATOR_SCOPE_CEILING = frozenset(
    {
        SCOPE_READ,
        SCOPE_JOBS,
        SCOPE_EDIT,
        SCOPE_FILES,
        SCOPE_DESTRUCTIVE,
    }
) | FEATURE_SCOPES
_VIEWER_SCOPE_CEILING = frozenset({SCOPE_READ}) | FEATURE_SCOPES


def role_scope_ceiling(role: str | None) -> frozenset[str]:
    """Scopes a person with this role may grant. ``owner`` matches admin."""
    from ..security.auth import ROLE_ADMIN, ROLE_OPERATOR, normalize_role

    named = normalize_role(role)
    if named == ROLE_ADMIN:
        return _OWNER_SCOPE_CEILING
    if named == ROLE_OPERATOR:
        return _OPERATOR_SCOPE_CEILING
    return _VIEWER_SCOPE_CEILING


def role_ceiling_label(role: str | None) -> str:
    from ..security.auth import ROLE_ADMIN, normalize_role

    if normalize_role(role) == ROLE_ADMIN:
        return "owner"
    return normalize_role(role)


def scopes_for_owner(owner: User, scopes: Iterable[str] | str | None) -> list[str]:
    """Return normalized scopes, or refuse when they exceed the owner."""
    if owner is None or not getattr(owner, "is_active", False):
        raise ScopeExceedsRole("The person who owns this token is not active")
    wanted = normalize_scopes(scopes)
    ceiling = role_scope_ceiling(getattr(owner, "role", None))
    extra = sorted(scope for scope in wanted if scope not in ceiling)
    if extra:
        who = role_ceiling_label(getattr(owner, "role", None))
        raise ScopeExceedsRole(
            f"A token cannot exceed its {who}. Remove: {', '.join(extra)}"
        )
    return wanted


def bound_scopes(token: ApiToken, owner: User | None) -> set[str]:
    """Scopes the token may use right now.

    A row with no owner keeps its saved scopes (tokens created before this
    ceiling). A row with an owner is limited to that person's role.
    """
    stored = parse_scopes(token.scopes)
    if not getattr(token, "created_by_user_id", None) or owner is None:
        return stored
    if not getattr(owner, "is_active", False):
        return set()
    return stored & role_scope_ceiling(getattr(owner, "role", None))


def parse_scopes(csv: str | None) -> set[str]:
    return set(normalize_scopes(csv or ""))


def token_has_scope(token: ApiToken, scope: str) -> bool:
    return scope in parse_scopes(token.scopes)


def feature_keys_allowed(scopes: set[str] | Iterable[str]) -> Optional[set[str]]:
    """Return set of feature keys allowed, or None if unrestricted (no feature:* scopes)."""
    sc = set(scopes)
    features = {k for k, scope in FEATURE_SCOPE_BY_KEY.items() if scope in sc}
    if not features and not (sc & FEATURE_SCOPES):
        return None
    return features


def token_allows_feature(scopes: set[str] | Iterable[str], feature_key: str) -> bool:
    allowed = feature_keys_allowed(scopes)
    if allowed is None:
        return True
    return feature_key in allowed


def server_feature_enabled(server: object, feature_key: str) -> bool:
    """Whether the server's feature flag allows acting on this feature key."""
    attr = SERVER_FEATURE_ATTR.get(feature_key)
    if not attr:
        return True
    return bool(getattr(server, attr, False))


def feature_disabled_message(feature_key: str) -> str:
    label = SERVER_FEATURE_LABEL.get(feature_key, feature_key)
    return f"{label} feature is disabled for this server"


def missing_scope_message(scope: str) -> str:
    return f"API token missing scope: {scope}"


def feature_scope_denied_message(feature_key: str) -> str:
    scope = FEATURE_SCOPE_BY_KEY.get(feature_key, f"feature:{feature_key}")
    return f"API token not allowed for feature: {feature_key} (need {scope})"


def hash_token(plain: str) -> str:
    return hashlib.sha256(plain.encode("utf-8")).hexdigest()


def generate_plaintext_token() -> str:
    return TOKEN_PREFIX + secrets.token_urlsafe(TOKEN_BYTES)


def suggest_mcp_token_name(now: datetime | None = None) -> str:
    """Default name when the Settings MCP agent preset is selected."""
    stamp = (now or datetime.utcnow()).strftime("%Y%m%d")
    return f"{MCP_NAME_PREFIX}agent-{stamp}"


def parse_expires_at_value(value: datetime | str | None) -> datetime | None:
    """Parse an absolute expiry from a datetime or ISO-ish string.

    Accepts ``YYYY-MM-DD``, ``YYYY-MM-DDTHH:MM``, ``YYYY-MM-DDTHH:MM:SS``,
    and trailing ``Z``. Naive values are treated as UTC. Empty → None.
    """
    if value is None:
        return None
    if isinstance(value, datetime):
        if value.tzinfo is not None:
            return value.astimezone(timezone.utc).replace(tzinfo=None)
        return value
    text = str(value).strip()
    if not text:
        return None
    text = text.replace("Z", "").replace("z", "")
    if "T" in text:
        date_part, time_part = text.split("T", 1)
    elif " " in text:
        date_part, time_part = text.split(" ", 1)
    else:
        date_part, time_part = text, "23:59:59"
    time_part = time_part.strip()
    if len(time_part) == 5:  # HH:MM from datetime-local
        time_part = f"{time_part}:00"
    try:
        parsed = datetime.fromisoformat(f"{date_part}T{time_part}")
    except ValueError as e:
        raise ValueError(f"Invalid expires_at: {value!r}") from e
    if parsed.tzinfo is not None:
        parsed = parsed.astimezone(timezone.utc).replace(tzinfo=None)
    return parsed


def resolve_expires_at(
    *,
    expires_preset: str | None = None,
    expires_at: datetime | str | None = None,
    now: datetime | None = None,
) -> datetime | None:
    """Resolve operator expiry selection to a naive-UTC datetime, or None (never).

    ``expires_preset``: ``none`` | ``30d`` | ``90d`` | ``custom``.
    When preset is ``custom`` (or omitted) and ``expires_at`` is set, that
    absolute value wins. Relative presets ignore ``expires_at``.
    """
    preset = (expires_preset or "").strip().lower() or None
    if preset and preset not in EXPIRES_PRESETS:
        raise ValueError(f"Invalid expires_preset: {expires_preset!r}")
    base = now or datetime.utcnow()
    if preset in (None, "none") and expires_at is None:
        return None
    if preset == "none":
        return None
    if preset == "30d":
        return base + timedelta(days=30)
    if preset == "90d":
        return base + timedelta(days=90)
    # custom, or absolute expires_at without a relative preset
    parsed = parse_expires_at_value(expires_at)
    if parsed is None:
        if preset == "custom":
            raise ValueError("Custom expiry requires expires_at")
        return None
    if parsed <= base:
        raise ValueError("expires_at must be in the future")
    return parsed


def mcp_endpoint_url(public_url: str | None) -> str:
    """Absolute hosted MCP URL. Token is never placed in the query string."""
    base = (public_url or "").strip().rstrip("/") or MCP_SNIPPET_PLACEHOLDER_URL
    return f"{base}{MCP_HTTP_PATH}"


def _public_url_warning(public_url: str | None) -> str:
    """One line when the snippet host is the placeholder, not the real origin."""
    if (public_url or "").strip():
        return ""
    return (
        "# WARNING: PIHERDER_PUBLIC_URL is unset. "
        f"Replace {MCP_SNIPPET_PLACEHOLDER_URL} before pasting.\n"
    )


def mcp_hosted_client_snippet(
    *,
    public_url: str | None,
    token_secret: str,
) -> str:
    """One-time copyable remote MCP config (URL + Bearer). Primary install path.

    The secret is embedded once in the flash banner. It is an HTTP header, not
    a query parameter. ``${…}`` placeholders are not used — many hosts do not
    expand them.
    """
    url = mcp_endpoint_url(public_url)
    secret = (token_secret or "").strip() or "ph_…"
    warning = _public_url_warning(public_url)
    payload = {
        "mcpServers": {
            "piherder": {
                "type": "http",
                "url": url,
                "headers": {"Authorization": f"Bearer {secret}"},
            }
        }
    }
    body = json.dumps(payload, indent=2)
    return (
        f"{warning}"
        "# Hosted MCP (default) — same host and port as this herder. Nothing else to run.\n"
        "# Cursor / Grok: .cursor/mcp.json. Claude Code: keep \"type\": \"http\".\n"
        "# The token is the Authorization header only. Do not put it in the URL.\n"
        f"{body}\n"
    )


def mcp_stdio_client_snippet(
    *,
    public_url: str | None,
    token_secret: str,
    prefer_pypi: bool = True,
) -> str:
    """Optional local stdio config (``uvx piherder-mcp``) for air-gapped agents.

    ``${PIHERDER_TOKEN}`` is *not* used here — many MCP hosts do not expand
    shell-style placeholders. The flash banner embeds the real secret once.
    """
    url = (public_url or "").strip().rstrip("/") or MCP_SNIPPET_PLACEHOLDER_URL
    secret = (token_secret or "").strip() or "ph_…"
    warning = _public_url_warning(public_url)
    if prefer_pypi:
        args_line = '      "args": ["piherder-mcp"],'
        cmd_note = (
            "# Prefer: uvx piherder-mcp\n"
            "# If the package is not on PyPI yet, use:\n"
            '#   "args": ["--from", "git+https://github.com/bjorngluck/piherder-mcp.git", "piherder-mcp"]\n'
        )
    else:
        args_line = (
            '      "args": ["--from", '
            '"git+https://github.com/bjorngluck/piherder-mcp.git", '
            '"piherder-mcp"],'
        )
        cmd_note = ""
    return (
        f"{warning}"
        f"export PIHERDER_URL='{url}'\n"
        f"export PIHERDER_TOKEN='{secret}'\n"
        "\n"
        f"{cmd_note}"
        "# Local / air-gapped — .cursor/mcp.json (stdio). Not required when /mcp is reachable.\n"
        "{\n"
        '  "mcpServers": {\n'
        '    "piherder": {\n'
        '      "command": "uvx",\n'
        f"{args_line}\n"
        '      "env": {\n'
        f'        "PIHERDER_URL": "{url}",\n'
        f'        "PIHERDER_TOKEN": "{secret}"\n'
        "      }\n"
        "    }\n"
        "  }\n"
        "}\n"
    )


def mcp_client_snippet(
    *,
    public_url: str | None,
    token_secret: str,
    prefer_pypi: bool = True,
) -> str:
    """Hosted config first, then the optional stdio fallback.

    Used by the token-create API. The Settings banner shows the two blocks
    separately so the copy button copies the hosted URL only.
    """
    hosted = mcp_hosted_client_snippet(
        public_url=public_url, token_secret=token_secret
    )
    local = mcp_stdio_client_snippet(
        public_url=public_url,
        token_secret=token_secret,
        prefer_pypi=prefer_pypi,
    )
    return hosted + "\n# Local / air-gapped fallback (optional)\n" + local


def normalize_allowed_cidrs(value: Iterable[str] | str | None) -> list[str]:
    """Parse CIDRs / single IPs from list, comma/newline-separated string. Invalid dropped."""
    if value is None:
        return []
    if isinstance(value, str):
        raw = [p.strip() for p in value.replace(";", "\n").replace(",", "\n").splitlines()]
    else:
        raw = [str(p).strip() for p in value]
    out: list[str] = []
    for item in raw:
        if not item:
            continue
        try:
            # Single IP → /32 or /128 network for uniform matching
            if "/" not in item:
                ip = ipaddress.ip_address(item)
                net = ipaddress.ip_network(f"{ip}/{ip.max_prefixlen}", strict=False)
            else:
                net = ipaddress.ip_network(item, strict=False)
            out.append(str(net))
        except ValueError:
            continue
    # stable unique
    seen: set[str] = set()
    unique: list[str] = []
    for c in out:
        if c not in seen:
            seen.add(c)
            unique.append(c)
    return unique


def allowed_cidrs_json(value: Iterable[str] | str | None) -> Optional[str]:
    cidrs = normalize_allowed_cidrs(value)
    if not cidrs:
        return None
    return json.dumps(cidrs)


def parse_allowed_cidrs(raw: str | None) -> list[str]:
    if not raw:
        return []
    try:
        data = json.loads(raw)
        if isinstance(data, list):
            return normalize_allowed_cidrs(data)
    except Exception:
        pass
    return normalize_allowed_cidrs(raw)


def client_ip_allowed(allowed_cidrs: list[str] | str | None, client_ip: str | None) -> bool:
    """Empty allowlist → any IP. Otherwise client must fall in a listed CIDR."""
    cidrs = (
        parse_allowed_cidrs(allowed_cidrs)
        if isinstance(allowed_cidrs, str) or allowed_cidrs is None
        else normalize_allowed_cidrs(allowed_cidrs)
    )
    if not cidrs:
        return True
    if not client_ip:
        return False
    try:
        addr = ipaddress.ip_address(client_ip.strip())
    except ValueError:
        return False
    for c in cidrs:
        try:
            if addr in ipaddress.ip_network(c, strict=False):
                return True
        except ValueError:
            continue
    return False


def _normalize_ip_candidate(raw: str | None) -> str:
    """Strip brackets/ports so '1.2.3.4:5678' or '[::1]:80' become parseable IPs."""
    s = (raw or "").strip()
    if not s:
        return ""
    if s.startswith("["):
        end = s.find("]")
        if end > 0:
            return s[1:end]
    # IPv4 host:port (single colon)
    if s.count(":") == 1:
        host, port = s.rsplit(":", 1)
        if port.isdigit():
            return host
    return s


def extract_client_ip(
    headers: dict | None,
    peer_host: str | None,
    *,
    trust_forwarded: bool | None = None,
    trusted_cidrs: list[str] | None = None,
) -> str:
    """Resolve client IP for API token allowlists (Caddy XFF / peer).

    Implementation lives in ``request_ip`` so audit logging uses the same rules.
    """
    from .request_ip import extract_client_ip as _extract

    return _extract(
        headers,
        peer_host,
        trust_forwarded=trust_forwarded,
        trusted_cidrs=trusted_cidrs,
    )


def create_api_token(
    session: Session,
    *,
    name: str,
    created_by: User | None,
    scopes: Iterable[str] | str | None = None,
    allowed_cidrs: Iterable[str] | str | None = None,
    expires_at: datetime | None = None,
) -> tuple[ApiToken, str]:
    """Create token row; returns (row, plaintext once)."""
    from .demo import raise_if_demo

    raise_if_demo("api_token")
    if created_by is not None:
        scopes = scopes_for_owner(created_by, scopes)
    plain = generate_plaintext_token()
    row = ApiToken(
        name=(name or "unnamed").strip()[:120] or "unnamed",
        token_prefix=plain[:12],
        token_hash=hash_token(plain),
        scopes=scopes_csv(scopes),
        allowed_cidrs=allowed_cidrs_json(allowed_cidrs),
        created_by_user_id=created_by.id if created_by else None,
        expires_at=expires_at,
    )
    session.add(row)
    session.commit()
    session.refresh(row)
    return row, plain


TOKEN_LIST_STATUSES = frozenset({"active", "revoked", "all"})


def normalize_token_list_status(status: str | None, *, include_revoked: bool | None = None) -> str:
    """active (default) | revoked | all. Legacy include_revoked=True → all."""
    if status is not None and str(status).strip():
        s = str(status).strip().lower()
        if s in TOKEN_LIST_STATUSES:
            return s
    if include_revoked is True:
        return "all"
    if include_revoked is False:
        return "active"
    return "active"


def list_api_tokens(
    session: Session,
    *,
    status: str | None = None,
    include_revoked: bool | None = None,
) -> list[ApiToken]:
    """List tokens for admin UI / API.

    status:
      active  — not revoked (default; kept for clean ops view)
      revoked — soft-revoked only (rows kept for audit/traceability)
      all     — every token row

    ``include_revoked`` is legacy: True → all, False → active.
    Revoke never deletes rows so audit links by token id stay valid.
    """
    filt = normalize_token_list_status(status, include_revoked=include_revoked)
    q = select(ApiToken).order_by(ApiToken.created_at.desc())
    rows = list(session.exec(q).all())
    if filt == "all":
        return rows
    if filt == "revoked":
        return [r for r in rows if r.revoked_at is not None]
    return [r for r in rows if r.revoked_at is None]


def count_api_tokens_by_status(session: Session) -> dict[str, int]:
    """Counts for filter pills: active / revoked / all."""
    rows = list(session.exec(select(ApiToken)).all())
    revoked = sum(1 for r in rows if r.revoked_at is not None)
    active = len(rows) - revoked
    return {"active": active, "revoked": revoked, "all": len(rows)}


def get_api_token(session: Session, token_id: int) -> Optional[ApiToken]:
    return session.get(ApiToken, token_id)


def revoke_api_token(session: Session, token: ApiToken) -> ApiToken:
    if token.revoked_at is None:
        token.revoked_at = datetime.utcnow()
        session.add(token)
        session.commit()
        session.refresh(token)
    return token


def update_api_token(
    session: Session,
    token: ApiToken,
    *,
    name: str | None = None,
    scopes: Iterable[str] | str | None = None,
    allowed_cidrs: Iterable[str] | str | None = None,
    update_cidrs: bool = False,
) -> ApiToken:
    """Update name, scopes, and/or IP allowlist. Does not change the secret.

    Pass update_cidrs=True to apply allowed_cidrs (including empty → clear allowlist).
    """
    if token.revoked_at is not None:
        raise ValueError("Cannot update a revoked token")
    if name is not None:
        token.name = (name or "unnamed").strip()[:120] or "unnamed"
    if scopes is not None:
        owner_id = getattr(token, "created_by_user_id", None)
        if owner_id:
            owner = session.get(User, owner_id)
            scopes = scopes_for_owner(owner, scopes)
        token.scopes = scopes_csv(scopes)
    if update_cidrs:
        token.allowed_cidrs = allowed_cidrs_json(allowed_cidrs)
    session.add(token)
    session.commit()
    session.refresh(token)
    return token


def rotate_api_token(session: Session, token: ApiToken) -> tuple[ApiToken, str]:
    """Issue a new secret for an active token; old secret stops working immediately.

    Returns (row, new_plaintext once). Name, scopes, and IP allowlist are preserved.
    """
    if token.revoked_at is not None:
        raise ValueError("Cannot rotate a revoked token")
    if token.expires_at and token.expires_at < datetime.utcnow():
        raise ValueError("Cannot rotate an expired token")
    plain = generate_plaintext_token()
    token.token_prefix = plain[:12]
    token.token_hash = hash_token(plain)
    # last_used stays historical; secret is brand new
    session.add(token)
    session.commit()
    session.refresh(token)
    return token, plain


def delete_api_token(session: Session, token: ApiToken) -> None:
    session.delete(token)
    session.commit()


def lookup_active_token(session: Session, plain: str) -> Optional[ApiToken]:
    """Find non-revoked, non-expired token by plaintext (no IP / last_used side effects)."""
    if not plain or not plain.startswith(TOKEN_PREFIX):
        return None
    h = hash_token(plain)
    row = session.exec(select(ApiToken).where(ApiToken.token_hash == h)).first()
    if not row or row.revoked_at is not None:
        return None
    if row.expires_at and row.expires_at < datetime.utcnow():
        return None
    return row


def touch_token_last_used(session: Session, token: ApiToken) -> ApiToken:
    token.last_used_at = datetime.utcnow()
    session.add(token)
    session.commit()
    session.refresh(token)
    return token


def diagnose_plaintext_token(
    session: Session,
    plain: str,
    *,
    client_ip: str | None = None,
    touch_last_used: bool = True,
) -> dict:
    """Admin “test now” diagnostic for a freshly shown secret.

    Does not require capability scopes (unlike GET /api/v1/health).
    Reports whether the secret is valid and whether *this* client IP would
    pass the token’s allowlist (important when allowlist targets n8n/HA only).
    """
    plain = (plain or "").strip()
    if not plain:
        return {
            "ok": False,
            "error": "missing_token",
            "detail": "No token secret provided",
            "client_ip": client_ip,
        }
    row = lookup_active_token(session, plain)
    if not row:
        return {
            "ok": False,
            "error": "invalid_or_revoked",
            "detail": "Invalid, revoked, or expired API token",
            "client_ip": client_ip,
        }
    cidrs = parse_allowed_cidrs(getattr(row, "allowed_cidrs", None))
    ip_allowed = client_ip_allowed(cidrs, client_ip) if cidrs else True
    public = token_public_dict(row)
    if cidrs and not ip_allowed:
        return {
            "ok": False,
            "error": "ip_not_allowed",
            "detail": (
                "Token is valid, but this client IP is not on the allowlist. "
                "That is expected when the allowlist is for automation hosts only."
            ),
            "client_ip": client_ip,
            "allowed_cidrs": cidrs,
            "token": public,
        }
    if touch_last_used:
        touch_token_last_used(session, row)
        public = token_public_dict(row)
    scopes = sorted(parse_scopes(row.scopes))
    return {
        "ok": True,
        "detail": "Token accepted",
        "client_ip": client_ip,
        "allowed_cidrs": cidrs,
        "scopes": scopes,
        "allowed_features": public.get("allowed_features"),
        "token": public,
        "has_read": SCOPE_READ in scopes,
        "has_jobs": SCOPE_JOBS in scopes,
        "has_edit": SCOPE_EDIT in scopes,
        "health_hint": (
            None
            if SCOPE_READ in scopes
            else "Token has no `read` scope — GET /api/v1/health will return 403 for automations using only this token."
        ),
    }


def verify_bearer_token(
    session: Session,
    plain: str,
    *,
    client_ip: str | None = None,
    check_ip: bool = True,
) -> Optional[ApiToken]:
    """Return active ApiToken for plaintext bearer value, or None.

    If check_ip and the token has an allowlist, client_ip must match.
    On success, updates last_used_at.
    """
    row = lookup_active_token(session, plain)
    if not row:
        return None
    if check_ip:
        cidrs = parse_allowed_cidrs(getattr(row, "allowed_cidrs", None))
        if cidrs and not client_ip_allowed(cidrs, client_ip):
            return None
    return touch_token_last_used(session, row)


def token_public_dict(token: ApiToken) -> dict:
    scopes = sorted(parse_scopes(token.scopes))
    cidrs = parse_allowed_cidrs(getattr(token, "allowed_cidrs", None))
    feat = feature_keys_allowed(set(scopes))
    return {
        "id": token.id,
        "name": token.name,
        "token_prefix": token.token_prefix,
        "scopes": scopes,
        "features_restricted": feat is not None,
        "allowed_features": sorted(feat) if feat is not None else None,
        "allowed_cidrs": cidrs,
        "created_by_user_id": token.created_by_user_id,
        "created_at": token.created_at.isoformat() if token.created_at else None,
        "last_used_at": token.last_used_at.isoformat() if token.last_used_at else None,
        "revoked_at": token.revoked_at.isoformat() if token.revoked_at else None,
        "expires_at": token.expires_at.isoformat() if token.expires_at else None,
        "active": token.revoked_at is None
        and (token.expires_at is None or token.expires_at >= datetime.utcnow()),
    }


def api_meta_dict() -> dict:
    """Machine-readable API catalog for GET /api/v1 and docs."""
    from .api_deprecation import stamp_catalog

    meta = {
        "version": "v1",
        "auth": {
            "type": "bearer",
            "token_prefix": TOKEN_PREFIX,
            "header": "Authorization: Bearer ph_…",
            "management": "Admin-only; Settings → API tokens or /api/v1/tokens (session)",
        },
        "scopes": {
            name: SCOPE_HELP[name]
            for name in sorted(VALID_SCOPES)
        },
        "scope_groups": {
            "capability": sorted(CAPABILITY_SCOPES),
            "feature": sorted(FEATURE_SCOPES),
        },
        "feature_notes": (
            "If no feature:* scopes are on a token, all server features are allowed "
            "for jobs/edits (subject to capability scopes and server feature flags)."
        ),
        "ip_restriction": (
            "Optional allowed_cidrs on each token (IPv4/IPv6 or CIDR). Empty = any IP. "
            "Client IP from X-Forwarded-For (first), X-Real-IP, or TCP peer."
        ),
        "endpoints": [
            {"method": "GET", "path": "/api/v1", "scope": "read", "summary": "API meta / catalog"},
            {"method": "GET", "path": "/api/v1/health", "scope": "read", "summary": "Token health + scopes"},
            {"method": "GET", "path": "/api/v1/summary", "scope": "read", "summary": "Fleet heartbeat (hosts, updates, jobs)"},
            {"method": "GET", "path": "/api/v1/servers", "scope": "read", "summary": "List servers"},
            {"method": "GET", "path": "/api/v1/servers/{id}", "scope": "read", "summary": "Server detail"},
            {"method": "GET", "path": "/api/v1/alerts", "scope": "read", "summary": "Open notifications"},
            {"method": "GET", "path": "/api/v1/inventory", "scope": "read", "summary": "Fleet Docker inventory snapshots (no SSH)"},
            {"method": "GET", "path": "/api/v1/servers/{id}/inventory", "scope": "read", "summary": "One host Docker inventory snapshot (no SSH)"},
            {
                "method": "GET",
                "path": "/api/v1/servers/{id}/backup/restore-preview",
                "scope": "read",
                "summary": (
                    "Scope read. SSH rsync dry-run against the host. "
                    "destination_id diffs that chosen copy. "
                    "changes include permission and owner. "
                    "120 second timeout. One preview at a time per host. "
                    "A busy host returns 409. Does not write to the host. Not a hosted MCP tool."
                ),
            },
            {"method": "GET", "path": "/api/v1/services", "scope": "read", "summary": "Fleet service up/down from stored monitor chips"},
            {
                "method": "PATCH",
                "path": "/api/v1/servers/{id}/features",
                "scope": "edit",
                "summary": "Enable/disable backup, os_patch, docker features",
            },
            {"method": "GET", "path": "/api/v1/servers/{id}/jobs", "scope": "read", "summary": "Jobs for server"},
            {"method": "POST", "path": "/api/v1/servers/{id}/jobs", "scope": "jobs", "summary": "Trigger job"},
            {
                "method": "POST",
                "path": "/api/v1/servers/{id}/docker/build-cache",
                "scope": "edit",
                "summary": (
                    "Prune the Docker build cache and the buildx cache. "
                    "One audit row. Not a docker_prune job and not scheduled."
                ),
            },
            {
                "method": "POST",
                "path": "/api/v1/servers/{id}/docker/prune",
                "scope": "edit",
                "summary": (
                    "Start a Docker prune job. images, containers, both, or networks. "
                    "Unused volumes are POST /docker/volumes with confirm true."
                ),
            },
            {
                "method": "POST",
                "path": "/api/v1/servers/{id}/docker/volumes",
                "scope": "edit",
                "summary": (
                    "Prune unused Docker volumes. dry_run true lists them and deletes nothing. "
                    "confirm true deletes them and writes one audit row "
                    "with source, deleted names, and bytes reclaimed. "
                    "Not a docker_prune job and not scheduled. "
                    "Dry-run first and get a human's OK."
                ),
            },
            {
                "method": "POST",
                "path": "/api/v1/servers/{id}/moves",
                "scope": "jobs",
                "summary": (
                    "Start a stop-first Move. Requires confirm, jobs, and docker. "
                    "Hosted MCP start_move calls this route. No undo."
                ),
            },
            {
                "method": "GET",
                "path": "/api/v1/discovery",
                "scope": "read",
                "summary": "List LAN Discovery integrations and the latest scan",
            },
            {
                "method": "GET",
                "path": "/api/v1/discovery/{id}",
                "scope": "read",
                "summary": "Recent LAN Discovery scans and a short device list",
            },
            {
                "method": "GET",
                "path": "/api/v1/discovery/{id}/runs/{run_id}",
                "scope": "read",
                "summary": "One LAN Discovery scan",
            },
            {
                "method": "POST",
                "path": "/api/v1/discovery/{id}/scans",
                "scope": "jobs",
                "summary": (
                    "Start a scan of the saved ranges. confirm must be true. "
                    "Hosted MCP start_discovery calls this route. No caller targets."
                ),
            },
            {
                "method": "GET",
                "path": "/api/v1/discovery/{id}/devices",
                "scope": "read",
                "summary": "Paged LAN Discovery devices. Optional state, limit, and offset.",
            },
            {
                "method": "PATCH",
                "path": "/api/v1/discovery/{id}/devices/{device_id}",
                "scope": "edit",
                "summary": "Rename a device or set known, new, or ignored",
            },
            {
                "method": "POST",
                "path": "/api/v1/discovery/{id}/devices/{device_id}/replace-stale-mac",
                "scope": "edit",
                "summary": "Ignore a stale MAC row and copy its custom fields onto this device",
            },
            {
                "method": "POST",
                "path": "/api/v1/discovery/{id}/devices/{device_id}/ignore",
                "scope": "edit",
                "summary": "Hide a LAN Discovery device",
            },
            {
                "method": "POST",
                "path": "/api/v1/discovery/{id}/devices/{device_id}/unignore",
                "scope": "edit",
                "summary": "Show a LAN Discovery device again",
            },
            {
                "method": "POST",
                "path": "/api/v1/discovery/{id}/devices/{device_id}/link",
                "scope": "edit",
                "summary": "Link a device to a fleet server",
            },
            {
                "method": "POST",
                "path": "/api/v1/discovery/{id}/devices/{device_id}/unlink",
                "scope": "edit",
                "summary": "Unlink a device. It becomes known.",
            },
            {
                "method": "DELETE",
                "path": "/api/v1/discovery/{id}/devices/{device_id}",
                "scope": "edit",
                "summary": "Purge one device. A linked device is refused. No undo.",
            },
            {
                "method": "POST",
                "path": "/api/v1/discovery/{id}/devices/purge-stale",
                "scope": "edit",
                "summary": "Purge offline devices. Linked devices stay. No undo.",
            },
            {
                "method": "POST",
                "path": "/api/v1/discovery/{id}/devices/{device_id}/scans",
                "scope": "jobs",
                "summary": (
                    "Scan one device inside the saved ranges. confirm must be true. "
                    "Hosted MCP scan_discovery_device calls this route."
                ),
            },
            {
                "method": "GET",
                "path": "/api/v1/admin/users",
                "scope": "admin",
                "summary": "List users. No password hash or TOTP secret.",
            },
            {
                "method": "GET",
                "path": "/api/v1/admin/users/{id}",
                "scope": "admin",
                "summary": "One user. No password hash or TOTP secret.",
            },
            {
                "method": "GET",
                "path": "/api/v1/admin/tokens",
                "scope": "admin",
                "summary": "List API tokens. No secret, hash, or prefix.",
            },
            {
                "method": "GET",
                "path": "/api/v1/admin/tokens/{id}",
                "scope": "admin",
                "summary": "One API token. No secret, hash, or prefix.",
            },
            {
                "method": "GET",
                "path": "/api/v1/admin/audit",
                "scope": "admin",
                "summary": "Audit log. Details and output are capped. Writes api_read when read audit is on.",
            },
            {
                "method": "GET",
                "path": "/api/v1/admin/audit/{id}",
                "scope": "admin",
                "summary": "One audit row. Details and output are capped. Writes api_read when read audit is on.",
            },
            {"method": "GET", "path": "/api/v1/jobs", "scope": "read", "summary": "List jobs"},
            {"method": "GET", "path": "/api/v1/jobs/{id}", "scope": "read", "summary": "Job detail"},
            {
                "method": "POST",
                "path": "/api/v1/maintenance/stale-data-cleanup",
                "scope": "jobs",
                "summary": "Queue stale data cleanup (not feature-restricted; not an MCP tool)",
            },
            {"method": "GET", "path": "/api/v1/servers/{id}/files", "scope": "files", "summary": "List a jail-relative directory (fleet)"},
            {"method": "GET", "path": "/api/v1/servers/{id}/files/download", "scope": "files", "summary": "Download one file (fleet)"},
            {"method": "POST", "path": "/api/v1/servers/{id}/files", "scope": "files", "summary": "Upload one file (fleet)"},
            {"method": "POST", "path": "/api/v1/servers/{id}/files/mkdir", "scope": "files", "summary": "Create a directory (fleet)"},
            {"method": "POST", "path": "/api/v1/servers/{id}/files/rename", "scope": "files", "summary": "Rename in the current directory (fleet)"},
            {"method": "DELETE", "path": "/api/v1/servers/{id}/files", "scope": "files", "summary": "Delete a file or empty directory (fleet)"},
        ],
        "job_types": sorted(JOB_FEATURE_KEY.keys()),
        "docs": {
            "markdown": "/static is app assets; human API guide: docs/API.md in the repo",
            "openapi": "/openapi.json",
            "swagger_ui": "/docs",
        },
        "mcp": {
            "path": MCP_HTTP_PATH,
            "transport": "streamable-http",
            "auth": "Authorization: Bearer ph_… (header only; not a query parameter)",
            "summary": (
                "Hosted MCP on this herder. Same scopes as /api/v1 except admin. "
                "stdio uvx piherder-mcp remains an optional air-gapped client."
            ),
        },
    }
    return stamp_catalog(meta)
