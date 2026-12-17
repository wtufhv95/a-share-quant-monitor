from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status

from app.auth import create_access_token, require_auth, verify_admin_password
from app.config import settings
from app.schemas import LoginRequest, TokenResponse

router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.post("/login", response_model=TokenResponse)
def login(payload: LoginRequest) -> TokenResponse:
    if not verify_admin_password(payload.password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="访问密码错误",
        )
    token = create_access_token("admin")
    return TokenResponse(
        access_token=token,
        expires_hours=settings.jwt_expire_hours,
    )


@router.get("/verify")
def verify(subject: str = Depends(require_auth)) -> dict:
    return {"valid": True, "subject": subject}
