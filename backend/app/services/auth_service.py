import os
import logging
from typing import Any, Dict, Optional, Tuple
from urllib.parse import urlencode

import requests

from backend.app.core.config import settings
from backend.app.core.security import is_auth_disabled

logger = logging.getLogger(__name__)

_OAUTH_PROVIDERS: Dict[str, Dict[str, str]] = {
    "google": {
        "authorize_url": "https://accounts.google.com/o/oauth2/v2/auth",
        "token_url": "https://oauth2.googleapis.com/token",
        "userinfo_url": "https://openidconnect.googleapis.com/v1/userinfo",
        "scope": "openid email profile",
    },
    "github": {
        "authorize_url": "https://github.com/login/oauth/authorize",
        "token_url": "https://github.com/login/oauth/access_token",
        "userinfo_url": "https://api.github.com/user",
        "scope": "user:email",
    },
    "facebook": {
        "authorize_url": "https://www.facebook.com/dialog/oauth",
        "token_url": "https://graph.facebook.com/oauth/access_token",
        "userinfo_url": "https://graph.facebook.com/me",
        "scope": "email,public_profile",
    },
}


def _get_api_key() -> Optional[str]:
    return settings.FIREBASE_API_KEY or os.environ.get("FIREBASE_API_KEY")


def _ensure_firebase_env() -> None:
    """Bridge backend/.env Firebase settings to shared_service.firebase_service env vars."""
    if os.environ.get("FIREBASE_CONFIG") or os.environ.get("FIREBASE_SERVICE_ACCOUNT"):
        return
    if settings.FIREBASE_SERVICE_ACCOUNT_JSON:
        os.environ["FIREBASE_SERVICE_ACCOUNT"] = settings.FIREBASE_SERVICE_ACCOUNT_JSON
    elif settings.FIREBASE_SERVICE_ACCOUNT_PATH:
        os.environ["FIREBASE_SERVICE_ACCOUNT"] = settings.FIREBASE_SERVICE_ACCOUNT_PATH


def _oauth_credentials(provider: str) -> Tuple[Optional[str], Optional[str]]:
    creds = {
        "google": (settings.GOOGLE_CLIENT_ID, settings.GOOGLE_CLIENT_SECRET),
        "github": (settings.GITHUB_CLIENT_ID, settings.GITHUB_CLIENT_SECRET),
        "facebook": (settings.FACEBOOK_CLIENT_ID, settings.FACEBOOK_CLIENT_SECRET),
    }
    return creds.get(provider, (None, None))


def _is_valid_credential(val: Optional[str]) -> bool:
    return bool(val and val.strip() and not val.strip().startswith("REPLACE"))


def get_enabled_providers() -> Dict[str, bool]:
    """Return whether auth is enabled and which OAuth providers are configured."""
    return {
        "auth_enabled": not is_auth_disabled(),
        **{
            p: all(_is_valid_credential(v) for v in _oauth_credentials(p))
            for p in _OAUTH_PROVIDERS
        },
    }


def build_oauth_authorize_url(provider: str, redirect_uri: str, state: str) -> str:
    """Build the OAuth 2.0 authorization URL for the given provider."""
    cfg = _OAUTH_PROVIDERS.get(provider)
    client_id, _ = _oauth_credentials(provider)
    if not cfg or not _is_valid_credential(client_id):
        raise ValueError(f"OAuth provider '{provider}' is not configured")

    params = {
        "client_id": client_id,
        "redirect_uri": redirect_uri,
        "scope": cfg["scope"],
        "state": state,
        "response_type": "code",
    }
    if provider == "google":
        params["access_type"] = "online"
        params["prompt"] = "select_account"
    return f"{cfg['authorize_url']}?{urlencode(params)}"


def exchange_oauth_code(provider: str, code: str, redirect_uri: str) -> Dict[str, Any]:
    """Exchange an OAuth authorization code for a normalized user profile."""
    cfg = _OAUTH_PROVIDERS.get(provider)
    client_id, client_secret = _oauth_credentials(provider)
    if not cfg or not _is_valid_credential(client_id) or not _is_valid_credential(client_secret):
        raise ValueError(f"OAuth provider '{provider}' is not configured")

    token_payload = {
        "client_id": client_id,
        "client_secret": client_secret,
        "code": code,
        "redirect_uri": redirect_uri,
    }
    if provider == "google":
        token_payload["grant_type"] = "authorization_code"

    token_res = requests.post(
        cfg["token_url"],
        data=token_payload,
        headers={"Accept": "application/json"},
        timeout=10,
    )
    if token_res.status_code != 200:
        raise ValueError(f"Failed to exchange {provider} code (HTTP {token_res.status_code})")

    access_token = token_res.json().get("access_token")
    if not access_token:
        raise ValueError(f"No access_token returned by {provider}")

    if provider == "facebook":
        user_res = requests.get(
            cfg["userinfo_url"],
            params={"fields": "id,name,email,picture", "access_token": access_token},
            timeout=10,
        )
    else:
        user_res = requests.get(
            cfg["userinfo_url"],
            headers={"Authorization": f"Bearer {access_token}", "Accept": "application/json"},
            timeout=10,
        )

    if user_res.status_code != 200:
        raise ValueError(f"Failed to fetch {provider} profile (HTTP {user_res.status_code})")

    profile = user_res.json()
    if provider == "google":
        return {
            "email": profile.get("email"),
            "name": profile.get("name") or profile.get("email"),
            "provider_user_id": profile.get("sub"),
            "provider": "google",
        }
    if provider == "github":
        email = profile.get("email")
        if not email:
            email = _fetch_github_primary_email(access_token)
        return {
            "email": email,
            "name": profile.get("name") or profile.get("login") or "GitHub User",
            "provider_user_id": str(profile.get("id")) if profile.get("id") is not None else None,
            "provider": "github",
        }
    # facebook
    return {
        "email": profile.get("email"),
        "name": profile.get("name") or "Facebook User",
        "provider_user_id": str(profile.get("id")) if profile.get("id") is not None else None,
        "provider": "facebook",
    }


def _fetch_github_primary_email(access_token: str) -> Optional[str]:
    """Fetch primary verified email from GitHub when public profile email is hidden."""
    try:
        res = requests.get(
            "https://api.github.com/user/emails",
            headers={"Authorization": f"Bearer {access_token}", "Accept": "application/json"},
            timeout=10,
        )
        if res.status_code == 200 and isinstance(res.json(), list):
            emails = res.json()
            for item in emails:
                if item.get("primary") and item.get("verified"):
                    return item.get("email")
            for item in emails:
                if item.get("verified"):
                    return item.get("email")
    except Exception:
        logger.debug("GitHub /user/emails fallback failed", exc_info=True)
    return None


def sign_in_with_email_password(email: str, password: str) -> Dict[str, Any]:
    api_key = _get_api_key()
    if not api_key:
        return {
            "success": True,
            "user_id": "dev-user-123",
            "email": email,
            "display_name": email.split("@")[0],
            "id_token": "mock-firebase-id-token",
            "error_message": None,
        }

    url = f"https://identitytoolkit.googleapis.com/v1/accounts:signInWithPassword?key={api_key}"
    payload = {"email": email, "password": password, "returnSecureToken": True}
    try:
        res = requests.post(url, json=payload, timeout=10)
        data = res.json()
        if res.status_code == 200:
            return {
                "success": True,
                "user_id": data.get("localId"),
                "email": data.get("email"),
                "display_name": data.get("displayName"),
                "id_token": data.get("idToken"),
                "error_message": None,
            }
        return {"success": False, "error_message": data.get("error", {}).get("message", "Login failed")}
    except Exception as e:
        return {"success": False, "error_message": str(e)}


def sign_up_with_email_password(email: str, password: str) -> Dict[str, Any]:
    api_key = _get_api_key()
    if not api_key:
        return {
            "success": True,
            "user_id": "dev-user-signup",
            "email": email,
            "display_name": email.split("@")[0],
            "id_token": "mock-firebase-id-token",
            "error_message": None,
        }

    url = f"https://identitytoolkit.googleapis.com/v1/accounts:signUp?key={api_key}"
    payload = {"email": email, "password": password, "returnSecureToken": True}
    try:
        res = requests.post(url, json=payload, timeout=10)
        data = res.json()
        if res.status_code == 200:
            return {
                "success": True,
                "user_id": data.get("localId"),
                "email": data.get("email"),
                "display_name": data.get("displayName"),
                "id_token": data.get("idToken"),
                "error_message": None,
            }
        return {"success": False, "error_message": data.get("error", {}).get("message", "Sign up failed")}
    except Exception as e:
        return {"success": False, "error_message": str(e)}


def resolve_or_create_user(
    email: Optional[str] = None,
    name: Optional[str] = None,
    provider: str = "email",
    provider_user_id: Optional[str] = None,
) -> str:
    """Resolve a login to a canonical user ID via Firestore `users` collection."""
    try:
        _ensure_firebase_env()
        from shared_service.firebase_service import resolve_or_create_user as fb_resolve
        return fb_resolve(email=email, name=name, provider=provider, provider_user_id=provider_user_id)
    except Exception:
        logger.warning("Canonical user resolution fell back locally", exc_info=True)
        return (email.strip().lower() if email and "@" in email else None) or f"{provider}:{provider_user_id or 'local'}"


def log_login_event(
    user_email: str,
    provider: str = "unknown",
    user_name: Optional[str] = None,
    user_id: Optional[str] = None,
) -> bool:
    try:
        _ensure_firebase_env()
        from shared_service.firebase_service import log_login_event as fb_log
        return fb_log(user_email=user_email, user_name=user_name, provider=provider, user_id=user_id)
    except Exception:
        logger.warning("Login event not recorded in Firestore", exc_info=True)
        return True
