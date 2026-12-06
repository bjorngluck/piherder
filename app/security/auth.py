from datetime import datetime, timedelta
from typing import Optional, List, Tuple
import hashlib
import secrets
import hmac
import io
import jwt
from jwt.exceptions import InvalidTokenError
from passlib.context import CryptContext
from fastapi import Depends, HTTPException, status, Request
from fastapi.responses import JSONResponse, RedirectResponse, Response
from fastapi.security import OAuth2PasswordBearer
from sqlmodel import Session, select
from ..models import User, TotpBackupCode, TrustedDevice
from ..database import get_session
from ..config import settings

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/auth/login", auto_error=False)

PENDING_2FA_MINUTES = 10
BACKUP_CODE_COUNT = 10
# Step-up after TOTP/passkey: short-lived grant to view decrypted secrets in UI
SECRETS_UNLOCK_MINUTES = 10
SECRETS_UNLOCK_COOKIE = "secrets_unlock"
# Step-up for Account mutations (SSO link/unlink, password remove/set)
ACCOUNT_STEPUP_MINUTES = 5
ACCOUNT_STEPUP_COOKIE = "account_stepup"


def account_stepup_minutes() -> int:
    try:
        from ..services.account_stepup import stepup_minutes

        return stepup_minutes("account")
    except Exception:
        return ACCOUNT_STEPUP_MINUTES


def secrets_unlock_minutes() -> int:
    try:
        from ..services.account_stepup import stepup_minutes

        return stepup_minutes("secrets")
    except Exception:
        return SECRETS_UNLOCK_MINUTES


def cookie_secure() -> bool:
    """Set Secure on session cookies when the public origin is HTTPS (or COOKIE_SECURE=true)."""
    flag = (getattr(settings, "COOKIE_SECURE", None) or "").strip().lower()
    if flag in ("1", "true", "yes", "on"):
        return True
    if flag in ("0", "false", "no", "off"):
        return False
    url = (settings.PIHERDER_PUBLIC_URL or "").strip().lower()
    return url.startswith("https://")


# Production rate limits (auth surfaces). Override with PIHERDER_DISABLE_AUTH_RATE_LIMIT for E2E.
LOGIN_RATE_MAX = 10  # failed/success attempts per window per IP
LOGIN_RATE_WINDOW = 300
TWOFA_RATE_MAX = 12
TWOFA_RATE_WINDOW = 300
REGISTER_RATE_MAX = 8
REGISTER_RATE_WINDOW = 600


def is_weak_secret_key(key: str | None = None) -> bool:
    """True when SECRET_KEY looks like a stock/dev default (must change in production)."""
    raw = (key if key is not None else getattr(settings, "SECRET_KEY", "") or "").strip()
    if not raw:
        return True
    if len(raw) < 24:
        return True
    lowered = raw.lower()
    # Phrase markers only — avoid flagging long random keys that merely contain
    # the substring "secret" (e.g. operator-chosen phrases).
    weak_markers = (
        "dev-secret",
        "change-me",
        "changeme",
        "change_in_prod",
        "change-in-prod",
        "please-change",
        "replace-me",
        "piherder-dev",
        "your-secret-here",
    )
    if any(m in lowered for m in weak_markers):
        return True
    # Exact trivial values (even if somehow long-padded)
    if lowered in ("secret", "password", "admin", "piherder", "example"):
        return True
    return False


def cookie_auth_kwargs(*, max_age: int) -> dict:
    """Shared flags for session cookies (HttpOnly, SameSite=Lax, Secure when HTTPS)."""
    return {
        "httponly": True,
        "max_age": max_age,
        "samesite": "lax",
        "secure": cookie_secure(),
        "path": "/",
    }


def cookie_delete_kwargs() -> dict:
    """Match set_cookie path/SameSite/Secure so browsers actually drop the cookie."""
    return {
        "path": "/",
        "samesite": "lax",
        "secure": cookie_secure(),
    }


# Trusted-device cookies must survive logout (skip 2FA on next login).
# Per-user names so two accounts on one browser do not overwrite each other.
TRUSTED_COOKIE_LEGACY = "trusted_device"


def trusted_cookie_name(user_id: int) -> str:
    return f"trusted_device_{int(user_id)}"


def read_trusted_device_token(cookies: dict, user_id: int) -> Optional[str]:
    """Prefer per-user cookie; fall back to legacy single-cookie name."""
    raw = (cookies or {}).get(trusted_cookie_name(user_id))
    if raw:
        return raw
    return (cookies or {}).get(TRUSTED_COOKIE_LEGACY) or None


def verify_password(plain: str, hashed: str) -> bool:
    # Truncate input to 72 bytes to be consistent with hashing (prevents library errors on long passwords).
    if isinstance(plain, str):
        plain = plain.encode("utf-8")[:72].decode("utf-8", errors="ignore")
    return pwd_context.verify(plain, hashed)


def get_password_hash(password: str) -> str:
    # bcrypt has a hard 72-byte limit on the password (from the bcrypt C lib / passlib).
    # Truncate here to prevent the library from ever raising "password cannot be longer than 72 bytes".
    # See: https://passlib.readthedocs.io/en/stable/lib/passlib.hash.bcrypt.html
    if isinstance(password, str):
        password = password.encode("utf-8")[:72].decode("utf-8", errors="ignore")
    return pwd_context.hash(password)


def create_access_token(data: dict, expires_delta: Optional[timedelta] = None) -> str:
    """Create a signed HS256 JWT (PyJWT + cryptography; no python-jose/ecdsa)."""
    to_encode = data.copy()
    expire = datetime.utcnow() + (expires_delta or timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES))
    to_encode.update({"exp": expire})
    token = jwt.encode(to_encode, settings.SECRET_KEY, algorithm=settings.ALGORITHM)
    # PyJWT 1.x returned bytes; 2.x returns str
    if isinstance(token, bytes):
        return token.decode("utf-8")
    return token


def user_session_version(user: User) -> int:
    """Integer embedded in session JWTs; bump to force logout everywhere."""
    try:
        return int(getattr(user, "session_version", 0) or 0)
    except (TypeError, ValueError):
        return 0


def create_user_access_token(
    user: User, expires_delta: Optional[timedelta] = None
) -> str:
    """Full session cookie JWT bound to the user's current session_version."""
    return create_access_token(
        {"sub": str(user.id), "sv": user_session_version(user)},
        expires_delta=expires_delta,
    )


def create_pending_2fa_token(user_id: int) -> str:
    """Short-lived token after password OK, before TOTP. Does not grant full access."""
    return create_access_token(
        {"sub": str(user_id), "2fa_pending": True},
        expires_delta=timedelta(minutes=PENDING_2FA_MINUTES),
    )


def create_secrets_unlock_token(user_id: int) -> str:
    """Short-lived step-up after TOTP/passkey re-check; required to view secret cleartext."""
    try:
        from ..services.account_stepup import stepup_minutes

        mins = stepup_minutes("secrets")
    except Exception:
        mins = SECRETS_UNLOCK_MINUTES
    return create_access_token(
        {"sub": str(user_id), "secrets_unlock": True},
        expires_delta=timedelta(minutes=mins),
    )


def secrets_unlock_active(request: Request, user: User) -> bool:
    """True if this browser has a valid step-up secrets unlock cookie for user."""
    if not user or not getattr(user, "id", None):
        return False
    raw = request.cookies.get(SECRETS_UNLOCK_COOKIE)
    if not raw:
        return False
    payload = decode_token_payload(raw)
    if not payload or not payload.get("secrets_unlock"):
        return False
    try:
        return int(payload.get("sub")) == int(user.id)
    except (TypeError, ValueError):
        return False


def create_account_stepup_token(user_id: int) -> str:
    """Short-lived step-up for Account SSO / password-sensitive actions."""
    try:
        from ..services.account_stepup import stepup_minutes

        mins = stepup_minutes("account")
    except Exception:
        mins = ACCOUNT_STEPUP_MINUTES
    return create_access_token(
        {"sub": str(user_id), "account_stepup": True},
        expires_delta=timedelta(minutes=mins),
    )


def account_stepup_active(request: Request, user: User) -> bool:
    """True if this browser has a valid Account step-up cookie for user."""
    if not user or not getattr(user, "id", None):
        return False
    raw = request.cookies.get(ACCOUNT_STEPUP_COOKIE)
    if not raw:
        return False
    payload = decode_token_payload(raw)
    if not payload or not payload.get("account_stepup"):
        return False
    try:
        return int(payload.get("sub")) == int(user.id)
    except (TypeError, ValueError):
        return False


def decode_token_payload(token: str) -> Optional[dict]:
    try:
        return jwt.decode(
            token,
            settings.SECRET_KEY,
            algorithms=[settings.ALGORITHM],
        )
    except InvalidTokenError:
        return None


def _extract_token(request: Request, token: Optional[str]) -> Optional[str]:
    auth_token = token
    if not auth_token:
        cookie = request.cookies.get("access_token")
        if cookie:
            if cookie.startswith("Bearer "):
                auth_token = cookie.split(" ", 1)[1]
            else:
                auth_token = cookie
    return auth_token


# RBAC roles (lowest → highest privilege)
ROLE_VIEWER = "viewer"
ROLE_OPERATOR = "operator"
ROLE_ADMIN = "admin"
VALID_ROLES = frozenset({ROLE_VIEWER, ROLE_OPERATOR, ROLE_ADMIN})
ROLE_RANK = {ROLE_VIEWER: 1, ROLE_OPERATOR: 2, ROLE_ADMIN: 3}

# Viewers may mutate only self-service / soft paths (not fleet jobs)
_VIEWER_WRITE_PREFIXES = (
    "/auth/logout",
    "/auth/account",
    "/auth/2fa",
    "/auth/force-password",
    "/auth/force-2fa",
    "/auth/me/",
    "/notifications/",
    "/api/push",
    "/reports/layout",
)
# Admin-only management surfaces (mutating methods on these prefixes)
_ADMIN_ONLY_PREFIXES = (
    "/auth/users",
    # Instance DR / control-plane writes (GET /herder-backups remains for all roles)
    "/herder-backups/run",
    "/herder-backups/restore",
    "/herder-backups/download",
    "/herder-backups/config",
    "/herder-backups/security",
    "/herder-backups/console",
    "/herder-backups/files",
    "/herder-backups/update-checks",
    "/herder-backups/timezone",
    "/herder-backups/delete",
    "/herder-backups/api-tokens",
    "/herder-backups/status",
)

# Paths allowed while must_change_password is set
_FORCE_PASSWORD_ALLOW = (
    "/auth/force-password",
    "/auth/logout",
    "/auth/login",
    "/static",
    "/favicon.ico",
    "/sw.js",
    "/manifest.webmanifest",
    "/health",
    "/ready",
)
# Paths allowed while force_2fa policy and user has no 2FA yet
_FORCE_2FA_ALLOW = (
    "/auth/force-2fa",
    "/auth/account",
    "/auth/logout",
    "/auth/login",
    "/auth/me/",
    "/static",
    "/favicon.ico",
    "/health",
    "/ready",
)
# Note: /auth/account/* (incl. webauthn register) is covered by "/auth/account" prefix match


class OnboardingRedirect(Exception):
    """Raised from get_current_user to force password / 2FA onboarding."""

    def __init__(self, location: str):
        self.location = location
        super().__init__(location)


LOGIN_PATH = "/auth/login"
LOGIN_REQUIRED_DETAIL = "Please log in to continue"


class LoginRequired(Exception):
    """No valid session. HTML/HTMX go to login; APIs stay JSON 401."""


def login_required_kind(request: Request) -> str:
    """How to present a missing session: ``redirect``, ``hx``, or ``json``."""
    path = request.url.path or ""
    if path.startswith("/api/v1") or path.startswith("/metrics"):
        return "json"
    if request.headers.get("hx-request"):
        return "hx"
    dest = (request.headers.get("sec-fetch-dest") or "").lower()
    mode = (request.headers.get("sec-fetch-mode") or "").lower()
    if dest == "document" or mode == "navigate":
        return "redirect"
    accept = (request.headers.get("accept") or "").lower()
    if "text/html" in accept:
        json_at = accept.find("application/json")
        html_at = accept.find("text/html")
        if json_at != -1 and json_at < html_at:
            return "json"
        return "redirect"
    return "json"


def login_required_http_response(request: Request) -> Response:
    """Browser pages → login; HTMX → ``HX-Redirect``; APIs → JSON 401."""
    kind = login_required_kind(request)
    headers = {"Cache-Control": "no-store"}
    if kind == "hx":
        headers["HX-Redirect"] = LOGIN_PATH
        return Response(status_code=status.HTTP_401_UNAUTHORIZED, headers=headers)
    if kind == "redirect":
        return RedirectResponse(url=LOGIN_PATH, status_code=303, headers=headers)
    headers["WWW-Authenticate"] = "Bearer"
    return JSONResponse(
        {"detail": LOGIN_REQUIRED_DETAIL},
        status_code=status.HTTP_401_UNAUTHORIZED,
        headers=headers,
    )


def force_2fa_required() -> bool:
    """True when force-2FA policy is on for *someone* (not user-specific)."""
    try:
        from ..services.account_stepup import force_2fa_required as _scope_on

        return _scope_on()
    except Exception:
        try:
            from ..services.app_settings import force_2fa_enabled

            return force_2fa_enabled()
        except Exception:
            return False


def user_has_second_factor(session: Session, user: User) -> bool:
    """True when TOTP is enabled and/or at least one WebAuthn passkey is enrolled."""
    if getattr(user, "totp_enabled", False) and getattr(user, "totp_secret_encrypted", None):
        return True
    try:
        from ..services.webauthn_svc import has_passkeys

        if getattr(user, "id", None) is not None:
            return has_passkeys(session, int(user.id))
    except Exception:
        pass
    return False


def _path_allowed(path: str, prefixes: tuple[str, ...]) -> bool:
    return any(path == p or path.startswith(p.rstrip("/") + "/") or path.startswith(p) for p in prefixes)


MCP_OAUTH_RETURN_COOKIE = "ph_mcp_oauth_return"


def mcp_oauth_return_target(request: Optional[Request]) -> Optional[str]:
    """Safe return path set while an MCP agent waits for an admin sign-in."""
    if request is None:
        return None
    raw = (request.cookies.get(MCP_OAUTH_RETURN_COOKIE) or "").strip()
    if not raw.startswith("/mcp/oauth/authorize?"):
        return None
    if len(raw) > 2000 or "\\" in raw or "://" in raw or raw.startswith("//"):
        return None
    return raw


def clear_mcp_oauth_return(response: Response, dest: str) -> None:
    if dest.startswith("/mcp/oauth/authorize"):
        response.delete_cookie(MCP_OAUTH_RETURN_COOKIE, path="/")


def login_success_redirect(
    user: User,
    session: Optional[Session],
    request: Optional[Request],
) -> RedirectResponse:
    """Redirect after login. An in-progress MCP consent is resumed once."""
    dest = post_login_path(user, session, request)
    response = RedirectResponse(url=dest, status_code=303)
    clear_mcp_oauth_return(response, dest)
    return response


def post_login_path(
    user: User,
    session: Optional[Session] = None,
    request: Optional[Request] = None,
) -> str:
    """Where to send the browser after a successful login / 2FA."""
    if getattr(user, "must_change_password", False):
        return "/auth/force-password"
    try:
        from ..services.account_stepup import force_2fa_applies

        applies = force_2fa_applies(user, request=request, session=session)
    except Exception:
        applies = force_2fa_required()
    # A passkey counts. Without a session we cannot see passkeys, so do not
    # send the user to the authenticator enroll wall on TOTP alone.
    if applies and session is not None and not user_has_second_factor(session, user):
        return "/auth/force-2fa"
    nxt = mcp_oauth_return_target(request)
    if nxt:
        return nxt
    return "/"


def normalize_role(role: str | None) -> str:
    """Map stored role to a known role. Unknown/empty → viewer (fail closed).

    ``owner`` is the 2.0 name for the admin role. Stored rows stay ``admin``.
    """
    r = (role or "").strip().lower()
    if r == "owner":
        r = ROLE_ADMIN
    return r if r in VALID_ROLES else ROLE_VIEWER


def user_role(user: User) -> str:
    return normalize_role(getattr(user, "role", None))


def role_at_least(user: User, min_role: str) -> bool:
    return ROLE_RANK.get(user_role(user), 0) >= ROLE_RANK.get(min_role, 99)


def count_active_admins(session: Session) -> int:
    """How many active users currently have the admin role."""
    users = session.exec(select(User).where(User.is_active == True)).all()  # noqa: E712
    return sum(1 for u in users if user_role(u) == ROLE_ADMIN)


def is_sole_admin(session: Session, user: User) -> bool:
    """True if this user is the only active admin (must not demote/disable)."""
    if user_role(user) != ROLE_ADMIN:
        return False
    return count_active_admins(session) <= 1


def _viewer_write_allowed(path: str) -> bool:
    if any(path.startswith(p) for p in _VIEWER_WRITE_PREFIXES):
        return True
    # Public demo shared login is viewer: still allow canned job clicks + pins
    # (mutations are simulated / personal; fleet config stays blocked by RBAC).
    # D5: simulated console ticket/grant POSTs (no live SSH).
    try:
        from ..services.demo import demo_mode

        if demo_mode():
            import re

            p = path or ""
            if re.match(r"^/servers/\d+/run(?:/|$)", p):
                return True
            if re.match(r"^/jobs/\d+/cancel$", p):
                return True
            if re.match(r"^/servers/\d+/console(?:/|$)", p):
                return True
            if p.startswith("/account/favourites"):
                return True
    except Exception:
        pass
    return False


def _admin_only_path(path: str) -> bool:
    if "/npm/proxy-hosts" in (path or ""):
        return True
    return any(path.startswith(p) for p in _ADMIN_ONLY_PREFIXES)


def get_current_user(
    request: Request,
    token: str = Depends(oauth2_scheme),
    session: Session = Depends(get_session)
) -> User:
    auth_token = _extract_token(request, token)
    if not auth_token:
        raise LoginRequired()

    try:
        payload = jwt.decode(
            auth_token,
            settings.SECRET_KEY,
            algorithms=[settings.ALGORITHM],
        )
        # Pending 2FA tokens must not grant access
        if payload.get("2fa_pending"):
            raise LoginRequired()
        user_id: Optional[int] = payload.get("sub")
        if user_id is None:
            raise LoginRequired()
    except InvalidTokenError:
        raise LoginRequired()

    user = session.get(User, int(user_id))
    if user is None or not user.is_active:
        raise LoginRequired()

    # Session invalidation: admin recovery / password change bumps session_version
    try:
        token_sv = int(payload.get("sv", 0) or 0)
    except (TypeError, ValueError):
        token_sv = 0
    if token_sv != user_session_version(user):
        raise LoginRequired()

    path = request.url.path or ""

    # First-login password change gate
    if getattr(user, "must_change_password", False) and not _path_allowed(
        path, _FORCE_PASSWORD_ALLOW
    ):
        raise OnboardingRedirect("/auth/force-password")

    # Force-2FA enroll wall (scope / grace / optional trusted-device skip)
    try:
        from ..services.account_stepup import force_2fa_applies as _force_applies

        _need_enroll = _force_applies(user, request=request, session=session)
    except Exception:
        _need_enroll = force_2fa_required()
    if (
        not getattr(user, "must_change_password", False)
        and _need_enroll
        and not user_has_second_factor(session, user)
        and not _path_allowed(path, _FORCE_2FA_ALLOW)
    ):
        raise OnboardingRedirect("/auth/force-2fa")

    # Enforce RBAC for mutating methods (GET stays open for all logged-in roles)
    method = (request.method or "GET").upper()
    if method in ("POST", "PUT", "PATCH", "DELETE"):
        role = user_role(user)
        if _admin_only_path(path) and role != ROLE_ADMIN:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Admin role required",
            )
        if role == ROLE_VIEWER and not _viewer_write_allowed(path):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Read-only account — operator or admin required for this action",
            )
    return user


def get_admin_user(user: User = Depends(get_current_user)) -> User:
    """Dependency for admin-only routes (GET included)."""
    if user_role(user) != ROLE_ADMIN:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin role required",
        )
    return user


def get_operator_user(user: User = Depends(get_current_user)) -> User:
    """Dependency requiring operator or admin (GET included)."""
    if not role_at_least(user, ROLE_OPERATOR):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Operator or admin role required",
        )
    return user


def get_console_user(user: User = Depends(get_current_user)) -> User:
    """Console routes: operator+ in production; any active user in DEMO_MODE (D5)."""
    try:
        from ..services.ssh_console import demo_console_allow_viewer

        if demo_console_allow_viewer():
            return user
    except Exception:
        pass
    if not role_at_least(user, ROLE_OPERATOR):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Operator or admin role required",
        )
    return user


def get_optional_current_user(
    request: Request,
    token: str = Depends(oauth2_scheme),
    session: Session = Depends(get_session)
) -> Optional[User]:
    """Use when login is optional (e.g. public landing page)."""
    try:
        return get_current_user(request, token, session)
    except (HTTPException, LoginRequired):
        return None


def authenticate_user(session: Session, email: str, password: str) -> Optional[User]:
    statement = select(User).where(User.email == email)
    user = session.exec(statement).first()
    if not user:
        return None
    # SSO-only accounts (password removed after OIDC link)
    if not getattr(user, "password_login_enabled", True):
        return None
    if not verify_password(password, user.hashed_password):
        return None
    return user


# --- TOTP / backup codes / trusted devices ---

def generate_totp_secret() -> str:
    import pyotp
    return pyotp.random_base32()


def encrypt_totp_secret(plain: str) -> str:
    from .encryption import encrypt_str
    return encrypt_str(plain)


def decrypt_totp_secret(cipher: str) -> str:
    from .encryption import decrypt_str
    return decrypt_str(cipher)


def totp_provisioning_uri(secret: str, email: str) -> str:
    import pyotp
    return pyotp.TOTP(secret).provisioning_uri(name=email, issuer_name="PiHerder")


def totp_qr_svg(uri: str, box_size: int = 6, border: int = 2) -> str:
    """Return SVG markup for a TOTP QR (no Pillow required — pure qrcode SVG backend)."""
    import qrcode
    import qrcode.image.svg

    qr = qrcode.QRCode(
        version=None,
        error_correction=qrcode.constants.ERROR_CORRECT_M,
        box_size=box_size,
        border=border,
        image_factory=qrcode.image.svg.SvgPathImage,
    )
    qr.add_data(uri)
    qr.make(fit=True)
    img = qr.make_image()
    # SvgPathImage exposes .to_string() in recent qrcode; fall back to save()
    if hasattr(img, "to_string"):
        raw = img.to_string()
        return raw.decode("utf-8") if isinstance(raw, (bytes, bytearray)) else str(raw)
    buf = io.BytesIO()
    img.save(buf)
    return buf.getvalue().decode("utf-8")


def totp_qr_data_uri(uri: str) -> Optional[str]:
    """SVG as data URI for <img src=...>. Prefer inline SVG when possible."""
    try:
        import base64
        svg = totp_qr_svg(uri)
        b64 = base64.b64encode(svg.encode("utf-8")).decode("ascii")
        return f"data:image/svg+xml;base64,{b64}"
    except Exception:
        return None


def verify_totp_code(secret: str, code: str) -> bool:
    import pyotp
    if not code:
        return False
    code = code.strip().replace(" ", "")
    return pyotp.TOTP(secret).verify(code, valid_window=1)


def hash_backup_code(code: str) -> str:
    return hashlib.sha256(code.strip().upper().encode("utf-8")).hexdigest()


def generate_backup_codes(count: int = BACKUP_CODE_COUNT) -> List[str]:
    codes = []
    for _ in range(count):
        raw = secrets.token_hex(4).upper()
        codes.append(f"{raw[:4]}-{raw[4:]}")
    return codes


def replace_backup_codes(session: Session, user_id: int, codes: List[str]) -> None:
    old = session.exec(select(TotpBackupCode).where(TotpBackupCode.user_id == user_id)).all()
    for row in old:
        session.delete(row)
    for code in codes:
        session.add(TotpBackupCode(user_id=user_id, code_hash=hash_backup_code(code)))
    session.commit()


def consume_backup_code(session: Session, user_id: int, code: str) -> bool:
    h = hash_backup_code(code)
    row = session.exec(
        select(TotpBackupCode).where(
            TotpBackupCode.user_id == user_id,
            TotpBackupCode.code_hash == h,
            TotpBackupCode.used_at.is_(None),
        )
    ).first()
    if not row:
        return False
    row.used_at = datetime.utcnow()
    session.add(row)
    session.commit()
    return True


def hash_device_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def create_trusted_device(
    session: Session,
    user_id: int,
    *,
    label: Optional[str] = None,
    user_agent: Optional[str] = None,
    ip: Optional[str] = None,
    days: Optional[int] = None,
) -> Tuple[str, TrustedDevice]:
    raw = secrets.token_urlsafe(32)
    days = days if days is not None else settings.TRUSTED_DEVICE_DAYS
    from ..services.nav_shortcuts import summarize_user_agent

    auto_label = summarize_user_agent(user_agent)
    dev = TrustedDevice(
        user_id=user_id,
        token_hash=hash_device_token(raw),
        label=(label or "").strip() or auto_label or "Trusted device",
        user_agent=(user_agent or "")[:300] or None,
        ip=ip,
        expires_at=datetime.utcnow() + timedelta(days=days),
        last_used_at=datetime.utcnow(),
    )
    session.add(dev)
    session.commit()
    session.refresh(dev)
    return raw, dev


def find_valid_trusted_device(session: Session, user_id: int, raw_token: str) -> Optional[TrustedDevice]:
    if not raw_token:
        return None
    h = hash_device_token(raw_token)
    dev = session.exec(
        select(TrustedDevice).where(
            TrustedDevice.user_id == user_id,
            TrustedDevice.token_hash == h,
        )
    ).first()
    if not dev:
        return None
    if dev.expires_at < datetime.utcnow():
        return None
    dev.last_used_at = datetime.utcnow()
    session.add(dev)
    session.commit()
    return dev


def ensure_trusted_device(
    session: Session,
    user_id: int,
    raw_token: Optional[str],
    *,
    label: Optional[str] = None,
    user_agent: Optional[str] = None,
    ip: Optional[str] = None,
    days: Optional[int] = None,
) -> Tuple[str, TrustedDevice, bool]:
    """Return (raw_token, device, created_new).

    If *raw_token* still validates for this user, refresh last_used (and leave
    the same token) so re-checking “Trust this device” does not duplicate rows.
    """
    if raw_token:
        existing = find_valid_trusted_device(session, user_id, raw_token)
        if existing:
            days_n = days if days is not None else settings.TRUSTED_DEVICE_DAYS
            existing.expires_at = datetime.utcnow() + timedelta(days=days_n)
            existing.last_used_at = datetime.utcnow()
            if user_agent:
                existing.user_agent = (user_agent or "")[:300] or existing.user_agent
            if ip:
                existing.ip = ip
            session.add(existing)
            session.commit()
            session.refresh(existing)
            return raw_token, existing, False
    raw, dev = create_trusted_device(
        session,
        user_id,
        label=label,
        user_agent=user_agent,
        ip=ip,
        days=days,
    )
    return raw, dev, True


def revoke_trusted_device(session: Session, user_id: int, device_id: int) -> bool:
    dev = session.get(TrustedDevice, device_id)
    if not dev or dev.user_id != user_id:
        return False
    session.delete(dev)
    session.commit()
    return True


def revoke_all_trusted_devices(session: Session, user_id: int) -> int:
    rows = list(session.exec(select(TrustedDevice).where(TrustedDevice.user_id == user_id)).all())
    for d in rows:
        session.delete(d)
    if rows:
        session.commit()
    return len(rows)


def list_trusted_devices(session: Session, user_id: int) -> List[TrustedDevice]:
    return list(
        session.exec(
            select(TrustedDevice)
            .where(TrustedDevice.user_id == user_id)
            .order_by(TrustedDevice.created_at.desc())
        ).all()
    )


# Simple in-memory rate limit for auth endpoints (per process)
_auth_attempts: dict = {}


def rate_limit_auth(key: str, max_attempts: int = 20, window_seconds: int = 300) -> bool:
    """Return True if allowed, False if rate limited."""
    import os

    # E2E / lab stacks do many logins in one suite (admin_page per test).
    if (os.environ.get("PIHERDER_DISABLE_AUTH_RATE_LIMIT") or "").strip().lower() in (
        "1",
        "true",
        "yes",
        "on",
    ):
        return True
    now = datetime.utcnow().timestamp()
    bucket = _auth_attempts.get(key, [])
    bucket = [t for t in bucket if now - t < window_seconds]
    if len(bucket) >= max_attempts:
        _auth_attempts[key] = bucket
        return False
    bucket.append(now)
    _auth_attempts[key] = bucket
    return True


def same_origin_request(request: Request) -> bool:
    """Best-effort same-origin check for cookie-session browser POSTs.

    When Origin (or Referer) is present and does not match the request host,
    return False. Missing headers are allowed (non-browser clients, TestClient,
    some same-site navigations). Bearer API callers skip this check at the
    middleware layer.
    """
    host = (request.headers.get("host") or "").split(",")[0].strip().lower()
    if not host:
        return True

    def _host_from_url(raw: str) -> str:
        s = (raw or "").strip()
        if not s:
            return ""
        try:
            # Avoid urllib dependency churn — parse lightly
            if "://" in s:
                s = s.split("://", 1)[1]
            s = s.split("/", 1)[0]
            s = s.split("?", 1)[0]
            return s.lower()
        except Exception:
            return ""

    fetch_site = (request.headers.get("sec-fetch-site") or "").strip().lower()
    if fetch_site == "cross-site":
        return False

    origin = (request.headers.get("origin") or "").strip()
    if origin and origin.lower() not in ("null",):
        oh = _host_from_url(origin)
        if oh and oh != host:
            return False
        return True

    referer = (request.headers.get("referer") or "").strip()
    if referer:
        rh = _host_from_url(referer)
        if rh and rh != host:
            return False
    return True
