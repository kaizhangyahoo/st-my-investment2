import logging
from datetime import datetime, timedelta, timezone
from typing import Optional
import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from backend.app.core.config import settings

logger = logging.getLogger(__name__)

security_scheme = HTTPBearer(auto_error=False)

def create_access_token(data: dict, expires_delta: Optional[timedelta] = None) -> str:
    to_encode = data.copy()
    expire = datetime.now(timezone.utc) + (expires_delta or timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES))
    to_encode.update({"exp": expire})
    return jwt.encode(to_encode, settings.JWT_SECRET, algorithm=settings.JWT_ALGORITHM)

def decode_access_token(token: str) -> Optional[dict]:
    try:
        return jwt.decode(token, settings.JWT_SECRET, algorithms=[settings.JWT_ALGORITHM])
    except Exception as e:
        # The class is the whole signal, and it is the one thing this used to throw away:
        # ExpiredSignatureError is a user whose tab was open too long, InvalidSignatureError is
        # someone forging a token, and collapsing both into `return None` made them
        # indistinguishable. Neither the message nor the token is logged -- the message adds
        # nothing a class name does not, and the token is a credential.
        logger.warning(
            "Bearer token rejected (%s); the caller receives a 401", type(e).__name__
        )
        return None

ANONYMOUS_AUTH_ENVIRONMENTS = frozenset({"development", "internal"})


def is_auth_disabled() -> bool:
    """Whether DISABLE_AUTH is honoured in the active environment."""
    return settings.DISABLE_AUTH and settings.ENVIRONMENT in ANONYMOUS_AUTH_ENVIRONMENTS


def get_current_user(credentials: Optional[HTTPAuthorizationCredentials] = Depends(security_scheme)) -> dict:
    if not credentials:
        if is_auth_disabled():
            logger.warning(
                "Anonymous dev identity granted (DISABLE_AUTH=True in %s)",
                settings.ENVIRONMENT,
                extra={"event": "auth.anonymous_fallback"},
            )
            return {"sub": "default", "email": "dev@local.host", "name": "Local Dev User", "provider": "local"}
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required",
            headers={"WWW-Authenticate": "Bearer"},
        )
    payload = decode_access_token(credentials.credentials)
    if not payload:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired token",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return payload

