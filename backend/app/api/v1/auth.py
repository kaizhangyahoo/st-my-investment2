import logging
import secrets
from datetime import timedelta
from typing import Optional
from urllib.parse import quote

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import RedirectResponse

from backend.app.core.config import settings
from backend.app.core.security import create_access_token, decode_access_token, get_current_user
from backend.app.schemas.auth import (
    AuthProvidersResponse,
    AuthResponse,
    LoginEventLog,
    LoginRequest,
    SignUpRequest,
    UserProfile,
)
from backend.app.services.auth_service import (
    build_oauth_authorize_url,
    exchange_oauth_code,
    get_enabled_providers,
    log_login_event,
    resolve_or_create_user,
    sign_in_with_email_password,
    sign_up_with_email_password,
)

router = APIRouter(prefix="/auth", tags=["auth"])

# Failures are already on the access line with Firebase's reason (e.g. INVALID_PASSWORD).
# Neither path logs the email: the user id is enough to correlate.
logger = logging.getLogger(__name__)


def _issue_session(
    *,
    email: Optional[str],
    name: Optional[str],
    provider: str,
    provider_user_id: Optional[str],
) -> tuple[str, str]:
    """Resolve canonical uid, record login_history in Firestore, and mint app JWT."""
    display_name = name or (email.split("@")[0] if email and "@" in email else f"{provider.title()} User")
    uid = resolve_or_create_user(
        email=email,
        name=display_name,
        provider=provider,
        provider_user_id=provider_user_id,
    )
    log_login_event(
        user_email=email or f"{provider}:{provider_user_id or uid}",
        provider=provider,
        user_name=display_name,
        user_id=uid,
    )
    token = create_access_token({
        "sub": uid,
        "user_id": uid,
        "email": email or "unknown",
        "name": display_name,
        "provider": provider,
    })
    return uid, token


def _oauth_redirect_uri(provider: str) -> str:
    base = settings.OAUTH_REDIRECT_BASE_URL.rstrip("/")
    return f"{base}{settings.API_V1_STR}/auth/oauth/{provider}/callback"


@router.get("/providers", response_model=AuthProvidersResponse)
def get_providers():
    return get_enabled_providers()


@router.post("/login", response_model=AuthResponse)
def login(payload: LoginRequest):
    result = sign_in_with_email_password(payload.email, payload.password)
    if not result.get("success"):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=result.get("error_message"))
    uid, token = _issue_session(
        email=result.get("email") or payload.email,
        name=result.get("display_name"),
        provider="email",
        provider_user_id=result.get("user_id"),
    )
    result["user_id"] = uid
    result["access_token"] = token
    logger.info("Login succeeded for user %s", uid, extra={"event": "auth.login.succeeded"})
    return result


@router.post("/signup", response_model=AuthResponse)
def signup(payload: SignUpRequest):
    result = sign_up_with_email_password(payload.email, payload.password)
    if not result.get("success"):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=result.get("error_message"))
    uid, token = _issue_session(
        email=result.get("email") or payload.email,
        name=result.get("display_name"),
        provider="email",
        provider_user_id=result.get("user_id"),
    )
    result["user_id"] = uid
    result["access_token"] = token
    logger.info("Signup succeeded for user %s", uid, extra={"event": "auth.signup.succeeded"})
    return result


@router.get("/oauth/{provider}/login")
def oauth_login(provider: str):
    providers = get_enabled_providers()
    if provider not in ("google", "github", "facebook"):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Unsupported OAuth provider")
    if not providers.get(provider):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"{provider.title()} OAuth is not configured")

    state = create_access_token(
        {"provider": provider, "nonce": secrets.token_urlsafe(16), "type": "oauth_state"},
        expires_delta=timedelta(minutes=10),
    )
    url = build_oauth_authorize_url(provider, _oauth_redirect_uri(provider), state)
    return RedirectResponse(url=url, status_code=status.HTTP_302_FOUND)


@router.get("/oauth/{provider}/callback")
def oauth_callback(
    provider: str,
    code: Optional[str] = None,
    state: Optional[str] = None,
    error: Optional[str] = None,
):
    frontend_base = settings.OAUTH_REDIRECT_BASE_URL.rstrip("/")
    if provider not in ("google", "github", "facebook"):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Unsupported OAuth provider")
    if error:
        return RedirectResponse(url=f"{frontend_base}/login?error={quote(error)}", status_code=status.HTTP_302_FOUND)
    if not code or not state:
        return RedirectResponse(url=f"{frontend_base}/login?error=missing_oauth_code", status_code=status.HTTP_302_FOUND)

    state_payload = decode_access_token(state)
    if not state_payload or state_payload.get("type") != "oauth_state" or state_payload.get("provider") != provider:
        return RedirectResponse(url=f"{frontend_base}/login?error=invalid_oauth_state", status_code=status.HTTP_302_FOUND)

    try:
        profile = exchange_oauth_code(provider, code, _oauth_redirect_uri(provider))
        uid, token = _issue_session(
            email=profile.get("email"),
            name=profile.get("name"),
            provider=provider,
            provider_user_id=profile.get("provider_user_id"),
        )
        logger.info("OAuth login succeeded for user %s via %s", uid, provider, extra={"event": "auth.oauth.succeeded"})
        return RedirectResponse(url=f"{frontend_base}/auth/callback?token={quote(token)}", status_code=status.HTTP_302_FOUND)
    except Exception as exc:
        logger.warning("OAuth callback failed for %s: %s", provider, exc)
        return RedirectResponse(url=f"{frontend_base}/login?error={quote(str(exc))}", status_code=status.HTTP_302_FOUND)


@router.get("/me", response_model=UserProfile)
def get_me(user: dict = Depends(get_current_user)):
    return {
        "email": user.get("email") or user.get("sub", "unknown"),
        "name": user.get("name", "User"),
        "provider": user.get("provider", "email"),
        "user_id": user.get("user_id") or user.get("sub") or "default",
    }


@router.post("/log-event")
def log_event(event: LoginEventLog):
    success = log_login_event(
        user_email=event.email or "unknown",
        provider=event.provider,
        user_name=event.user_name,
        user_id=event.user_id,
    )
    return {"status": "logged" if success else "failed"}
