"""
Customer authentication -- completely separate from staff auth (app/core/auth).

* Access token: a JWT whose `sub` is `c:<portal_accounts.id>` and which carries `scope = "customer"`.
  The staff decorator does `int(sub)`, so a customer token is rejected on every staff route no matter
  which claims it has -- and `require_customer` below only accepts the `c:` subject + customer scope,
  so a staff token (`sub` = plain user id) is rejected on every customer route.
* Refresh token: opaque random string, only its SHA-256 is stored (`portal_refresh_tokens`), rotated
  on each use; a reused/revoked token is rejected.
* Every customer request resolves `g.portal_account` and `g.portal_customer_id`; services filter by
  `g.portal_customer_id`, never by an id taken from the request.
"""
import hashlib
import secrets
from datetime import datetime, timedelta
from functools import wraps

from flask import current_app, g, request
from flask_jwt_extended import create_access_token, get_jwt, get_jwt_identity, verify_jwt_in_request
from flask_jwt_extended.exceptions import JWTExtendedException, NoAuthorizationError
from jwt import ExpiredSignatureError, PyJWTError

from app.core.auth.exceptions import AuthenticationError, AuthenticationFailed
from app.core.auth.services import hash_password, verify_password
from app.extensions import db
from app.modules.client_portal.models import PortalAccount, PortalActivityLog, PortalRefreshToken

CUSTOMER_SCOPE = "customer"
SUBJECT_PREFIX = "c:"
MAX_FAILED_LOGINS = 5
LOCK_MINUTES = 15
# access level -> what the account may do (the staff panel sets the level per account)
LEVELS = {
    "VIEWER": {"prices"},                          # فقط مشاهده قیمت‌ها
    "ORDERER": {"prices", "orders", "tickets"},    # + ثبت سفارش و تیکت
}
LEVEL_LABELS = {"VIEWER": "مشاهده قیمت", "ORDERER": "قیمت، سفارش و تیکت"}


def abilities(account: PortalAccount) -> set[str]:
    return LEVELS.get(account.access_level, set())


def _hash(raw: str) -> str:
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def client_ip() -> str | None:
    return request.remote_addr


def log_activity(account: PortalAccount | None, action: str, *, detail: str | None = None, success: bool = True,
                 username: str | None = None, customer_id: int | None = None) -> None:
    db.session.add(PortalActivityLog(
        customer_id=account.customer_id if account else customer_id,
        account_id=account.id if account else None,
        username=(account.username if account else username),
        action=action, detail=(detail or None) and detail[:255], success=success,
        ip_address=client_ip(), user_agent=(request.headers.get("User-Agent") or "")[:255] or None,
    ))


def _issue_tokens(account: PortalAccount) -> tuple[str, str]:
    access = create_access_token(
        identity=f"{SUBJECT_PREFIX}{account.id}",
        additional_claims={"scope": CUSTOMER_SCOPE},
    )
    raw = secrets.token_urlsafe(48)
    days = int(current_app.config.get("REFRESH_TOKEN_EXPIRES_DAYS", 14))
    db.session.add(PortalRefreshToken(
        account_id=account.id, token_hash=_hash(raw), expires_at=datetime.utcnow() + timedelta(days=days)
    ))
    return access, raw


def _usable(account: PortalAccount | None) -> bool:
    """Account, its customer-bank company and both flags must be live."""
    if account is None or not account.is_active or account.deleted_at is not None:
        return False
    customer = account.customer
    return customer is not None and customer.deleted_at is None and bool(customer.is_active)


def login(username: str, password: str) -> tuple[PortalAccount, str, str]:
    username = (username or "").strip().lower()
    account = db.session.query(PortalAccount).filter(
        db.func.lower(PortalAccount.username) == username, PortalAccount.deleted_at.is_(None)
    ).first()
    now = datetime.utcnow()
    if account is not None and account.locked_until and account.locked_until > now:
        log_activity(account, "LOGIN_FAILED", detail="locked", success=False)
        db.session.commit()
        raise AuthenticationFailed("Invalid credentials.")
    ok = account is not None and verify_password(password or "", account.password_hash)
    if not ok or not _usable(account):
        if account is not None and not ok:
            account.failed_login_count = (account.failed_login_count or 0) + 1
            if account.failed_login_count >= MAX_FAILED_LOGINS:
                account.locked_until = now + timedelta(minutes=LOCK_MINUTES)
                account.failed_login_count = 0
        log_activity(account, "LOGIN_FAILED", success=False, username=username)
        db.session.commit()
        # one message for every reason: unknown user, bad password, disabled account/company, locked
        raise AuthenticationFailed("Invalid credentials.")
    account.failed_login_count = 0
    account.locked_until = None
    account.last_login_at = now
    account.last_login_ip = client_ip()
    access, raw = _issue_tokens(account)
    log_activity(account, "LOGIN")
    db.session.commit()
    return account, access, raw


def refresh(raw_token: str | None) -> tuple[PortalAccount, str, str]:
    if not raw_token:
        raise AuthenticationFailed("Invalid refresh token.")
    row = db.session.query(PortalRefreshToken).filter_by(token_hash=_hash(raw_token)).first()
    now = datetime.utcnow()
    if row is None or row.revoked_at is not None or row.expires_at <= now:
        if row is not None and row.revoked_at is not None:  # reuse of a rotated token: kill the whole family
            db.session.query(PortalRefreshToken).filter_by(account_id=row.account_id, revoked_at=None).update(
                {"revoked_at": now})
            db.session.commit()
        raise AuthenticationFailed("Invalid refresh token.")
    account = db.session.get(PortalAccount, row.account_id)
    if not _usable(account):
        raise AuthenticationFailed("Invalid refresh token.")
    row.revoked_at = now
    access, new_raw = _issue_tokens(account)
    db.session.commit()
    return account, access, new_raw


def logout(account: PortalAccount, raw_token: str | None) -> None:
    if raw_token:
        row = db.session.query(PortalRefreshToken).filter_by(
            token_hash=_hash(raw_token), account_id=account.id).first()
        if row is not None and row.revoked_at is None:
            row.revoked_at = datetime.utcnow()
    log_activity(account, "LOGOUT")
    db.session.commit()


def revoke_all(account_id: int) -> None:
    db.session.query(PortalRefreshToken).filter_by(account_id=account_id, revoked_at=None).update(
        {"revoked_at": datetime.utcnow()})


def set_password(account: PortalAccount, new_password: str, *, must_change: bool = False) -> None:
    account.password_hash = hash_password(new_password)
    account.must_change_password = must_change
    account.failed_login_count = 0
    account.locked_until = None
    revoke_all(account.id)


def _authenticate_request() -> PortalAccount:
    try:
        verify_jwt_in_request()
    except NoAuthorizationError as exc:
        raise AuthenticationError("missing_token", "Authentication token is required.") from exc
    except ExpiredSignatureError as exc:
        raise AuthenticationError("token_expired", "Authentication token has expired.") from exc
    except (JWTExtendedException, PyJWTError) as exc:
        raise AuthenticationError("invalid_token", "Invalid authentication token.") from exc
    claims = get_jwt()
    subject = str(get_jwt_identity() or "")
    if claims.get("type") != "access" or claims.get("scope") != CUSTOMER_SCOPE or not subject.startswith(SUBJECT_PREFIX):
        raise AuthenticationError("invalid_token", "Invalid authentication token.")  # e.g. a staff token
    try:
        account_id = int(subject[len(SUBJECT_PREFIX):])
    except (TypeError, ValueError) as exc:
        raise AuthenticationError("invalid_token", "Invalid authentication token.") from exc
    account = db.session.get(PortalAccount, account_id)
    # re-read from the DB on every request: a disabled account / company loses access immediately,
    # and the company id is taken from the row, never from the token claim.
    if not _usable(account):
        raise AuthenticationError("invalid_token", "Invalid authentication token.")
    return account


def require_customer(fn=None, *, ability: str | None = None):
    """Authenticate a customer account; optionally require one ability (prices/orders/tickets)."""
    def decorator(view):
        @wraps(view)
        def wrapper(*args, **kwargs):
            account = _authenticate_request()
            if ability is not None and ability not in abilities(account):
                from app.permissions.exceptions import PermissionDeniedError
                raise PermissionDeniedError("permission_denied", "Your account level does not allow this action.")
            g.portal_account = account
            g.portal_customer_id = account.customer_id
            return view(*args, **kwargs)
        return wrapper
    return decorator(fn) if fn is not None else decorator
