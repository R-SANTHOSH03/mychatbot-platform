import logging
from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.config import settings
from app.core.database import get_db
from app.core.security import (
    create_access_token,
    generate_reset_token,
    hash_password,
    hash_token,
    verify_password,
)
from app.models import Organization, PasswordResetToken, User, UserRole
from app.models.base import utcnow
from app.schemas import (
    ForgotPasswordRequest,
    LoginRequest,
    MeResponse,
    MessageResponse,
    OrganizationOut,
    RegisterRequest,
    ResetPasswordRequest,
    TokenResponse,
    UserOut,
)
from app.services.audit import log_event
from app.services.slug import unique_org_slug

router = APIRouter(prefix="/api/auth", tags=["auth"])
logger = logging.getLogger("mychatbot.auth")


def _token_response(user: User) -> TokenResponse:
    token = create_access_token(user.id, user.organization_id, user.role.value)
    return TokenResponse(access_token=token, user=UserOut.model_validate(user))


@router.post("/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
def register(body: RegisterRequest, request: Request, db: Session = Depends(get_db)):
    """Registers a new company and its first admin user."""
    email = body.email.lower()
    if db.scalar(select(User.id).where(User.email == email)):
        raise HTTPException(status.HTTP_409_CONFLICT, "An account with this email already exists")

    org = Organization(
        name=body.organization_name.strip(),
        slug=unique_org_slug(db, body.organization_name),
        industry=body.industry,
        website=body.website,
        contact_email=email,
    )
    db.add(org)
    db.flush()

    user = User(
        organization_id=org.id,
        email=email,
        full_name=body.full_name.strip(),
        password_hash=hash_password(body.password),
        role=UserRole.ORG_ADMIN,
        last_login_at=utcnow(),
    )
    db.add(user)
    db.flush()
    log_event(db, "organization.registered", organization_id=org.id, user_id=user.id,
              target_type="organization", target_id=org.id, request=request)
    db.commit()
    return _token_response(user)


@router.post("/login", response_model=TokenResponse)
def login(body: LoginRequest, request: Request, db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(User.email == body.email.lower()))
    if user is None or not verify_password(body.password, user.password_hash):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid email or password")
    if not user.is_active:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "This user account is disabled")
    if user.organization_id:
        org = db.get(Organization, user.organization_id)
        if org is None or not org.is_active:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Your organization is deactivated")

    user.last_login_at = utcnow()
    log_event(db, "user.login", organization_id=user.organization_id, user_id=user.id, request=request)
    db.commit()
    return _token_response(user)


@router.post("/logout", response_model=MessageResponse)
def logout(request: Request, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    # Tokens are stateless JWTs: the client discards the token. We record the event.
    log_event(db, "user.logout", organization_id=user.organization_id, user_id=user.id, request=request)
    db.commit()
    return MessageResponse(message="Logged out")


@router.get("/me", response_model=MeResponse)
def me(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    org = db.get(Organization, user.organization_id) if user.organization_id else None
    return MeResponse(
        user=UserOut.model_validate(user),
        organization=OrganizationOut.model_validate(org) if org else None,
    )


@router.post("/forgot-password", response_model=MessageResponse)
def forgot_password(body: ForgotPasswordRequest, db: Session = Depends(get_db)):
    """Always returns the same message so attackers cannot discover registered emails."""
    user = db.scalar(select(User).where(User.email == body.email.lower()))
    if user and user.is_active:
        raw, hashed = generate_reset_token()
        db.add(PasswordResetToken(
            user_id=user.id,
            token_hash=hashed,
            expires_at=utcnow() + timedelta(minutes=settings.PASSWORD_RESET_EXPIRE_MINUTES),
        ))
        db.commit()
        # TODO (later phase): send by email. In development the link is printed to the server log.
        if settings.ENVIRONMENT == "development":
            logger.warning("Password reset link: http://localhost:3000/reset-password?token=%s", raw)
    return MessageResponse(message="If that email exists, a reset link has been sent.")


@router.post("/reset-password", response_model=MessageResponse)
def reset_password(body: ResetPasswordRequest, request: Request, db: Session = Depends(get_db)):
    record = db.scalar(select(PasswordResetToken).where(PasswordResetToken.token_hash == hash_token(body.token)))
    if record is None or record.used_at is not None or record.expires_at < utcnow():
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Reset link is invalid or has expired")

    user = db.get(User, record.user_id)
    user.password_hash = hash_password(body.new_password)
    record.used_at = utcnow()
    log_event(db, "user.password_reset", organization_id=user.organization_id, user_id=user.id, request=request)
    db.commit()
    return MessageResponse(message="Password updated. You can now log in.")
