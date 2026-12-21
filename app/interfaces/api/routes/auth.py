import hmac

from fastapi import APIRouter, HTTPException, Request, status
from pydantic import BaseModel, Field

from app.core.captcha import verify_turnstile_token
from app.core.config import settings
from app.core.rate_limit import (
    clear_login_attempts,
    consume_captcha_verified_attempt,
    consume_login_attempt,
    get_client_ip,
    record_failed_login,
)
from app.core.security import create_access_token, verify_password

router = APIRouter(prefix="/auth", tags=["Auth"])


class LoginRequest(BaseModel):
    username: str = Field(max_length=256)
    password: str = Field(max_length=256)
    captcha_token: str | None = None


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"


@router.post("/token", response_model=TokenResponse)
async def login(request: Request, credentials: LoginRequest):
    # Apply IP limits and determine whether this request needs a CAPTCHA.
    captcha_required = await consume_login_attempt(request, credentials.username)
    if captcha_required:
        if not credentials.captcha_token:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={
                    "code": "captcha_required",
                    "message": "Complete the CAPTCHA challenge and retry login.",
                },
            )

        client_ip = get_client_ip(request)
        if not await verify_turnstile_token(credentials.captcha_token, client_ip):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={
                    "code": "captcha_failed",
                    "message": "CAPTCHA verification failed. Please try again.",
                },
            )

        # Count only tokens that Cloudflare has verified successfully.
        await consume_captcha_verified_attempt(request)

    # Fail closed: no password is accepted until an admin hash is configured.
    if not settings.admin_password_hash:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Administrator login is not configured",
        )

    # Always run the password check, then compare the username in constant time,
    # so response time does not reveal whether the username exists.
    password_ok = verify_password(
        credentials.password,
        settings.admin_password_hash,
    )
    username_ok = hmac.compare_digest(
        credentials.username.encode("utf-8"),
        settings.admin_username.encode("utf-8"),
    )
    if not (username_ok and password_ok):
        await record_failed_login(credentials.username)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid credentials",
        )

    await clear_login_attempts(request, credentials.username)
    token = create_access_token(subject=str(settings.admin_user_id))
    return TokenResponse(access_token=token)
