"""Sign up, sign in, and the free email one time passcode."""
from __future__ import annotations

from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.config import settings
from app.core.security import (
    create_access_token, create_refresh_token, decode_token, generate_otp,
    hash_otp, hash_password, verify_otp, verify_password,
)
from app.db.base import utcnow
from app.db.session import get_db
from app.models.enums import OrgKind, UserRole
from app.models.organization import OneTimeCode, Organization, User
from app.schemas.auth import (
    LoginRequest, OrganizationOut, OrganizationUpdate, OtpRequest, OtpVerify,
    PasswordChange, ProfileUpdate, RefreshRequest, RegisterRequest,
    TokenResponse, UserOut,
)
from app.services import notifications

router = APIRouter(prefix="/auth", tags=["auth"])

MAX_OTP_ATTEMPTS = 5

DEFAULT_ROLE_FOR_KIND = {
    OrgKind.BUSINESS.value: UserRole.OWNER.value,
    OrgKind.NGO.value: UserRole.NGO_COORDINATOR.value,
    OrgKind.RECOVERY_PARTNER.value: UserRole.OWNER.value,
}


def _token_response(db: Session, user: User) -> TokenResponse:
    user.last_login_at = utcnow()
    db.flush()
    organization = (
        db.get(Organization, user.organization_id) if user.organization_id else None
    )
    claims = {
        "role": user.role,
        "org": user.organization_id,
        "org_kind": organization.kind if organization else None,
    }
    return TokenResponse(
        access_token=create_access_token(str(user.id), claims),
        refresh_token=create_refresh_token(str(user.id)),
        expires_in=settings.access_token_minutes * 60,
        user=UserOut.model_validate(user),
        organization=(
            OrganizationOut.model_validate(organization) if organization else None
        ),
    )


@router.post("/register", response_model=TokenResponse,
             status_code=status.HTTP_201_CREATED)
def register(payload: RegisterRequest, db: Session = Depends(get_db)):
    """Create an organisation and its first user in one step."""
    email = payload.email.lower().strip()
    exists = db.execute(
        select(User).where(func.lower(User.email) == email)
    ).scalar_one_or_none()
    if exists is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account already exists for this email address.",
        )

    org_data = payload.organization
    organization = Organization(
        name=org_data.name.strip(),
        kind=org_data.kind.value,
        subtype=org_data.subtype,
        address=org_data.address, city=org_data.city, pincode=org_data.pincode,
        latitude=org_data.latitude, longitude=org_data.longitude,
        phone=org_data.phone, contact_email=email,
        accepted_categories=org_data.accepted_categories,
        daily_capacity_meals=org_data.daily_capacity_meals,
        has_cold_storage=org_data.has_cold_storage,
        has_own_transport=org_data.has_own_transport,
        service_radius_km=org_data.service_radius_km,
        storage_capacity_units=org_data.storage_capacity_units,
        operating_hours=org_data.operating_hours or {},
    )
    db.add(organization)
    db.flush()

    user = User(
        email=email, password_hash=hash_password(payload.password),
        full_name=payload.full_name.strip(), phone=payload.phone,
        role=(payload.role.value if payload.role
              else DEFAULT_ROLE_FOR_KIND.get(org_data.kind.value, UserRole.STAFF.value)),
        organization_id=organization.id,
    )
    db.add(user)
    db.flush()
    return _token_response(db, user)


@router.post("/login", response_model=TokenResponse)
def login(payload: LoginRequest, db: Session = Depends(get_db)):
    email = payload.email.lower().strip()
    user = db.execute(
        select(User).where(func.lower(User.email) == email)
    ).scalar_one_or_none()
    # The same message either way, so the endpoint cannot be used to discover
    # which email addresses have accounts.
    if user is None or not user.password_hash or not verify_password(
        payload.password, user.password_hash
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="That email and password do not match.",
        )
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="This account is disabled."
        )
    return _token_response(db, user)


@router.post("/otp/request", status_code=status.HTTP_202_ACCEPTED)
def request_otp(payload: OtpRequest, db: Session = Depends(get_db)):
    """Email a passcode. Free, unlike SMS, and good enough for shop staff."""
    email = payload.email.lower().strip()
    user = db.execute(
        select(User).where(func.lower(User.email) == email)
    ).scalar_one_or_none()

    if user is not None:
        code = generate_otp()
        record = db.execute(
            select(OneTimeCode).where(OneTimeCode.email == email,
                                      OneTimeCode.purpose == "login")
        ).scalar_one_or_none()
        if record is None:
            record = OneTimeCode(email=email, purpose="login", code_hash="")
            db.add(record)
        record.code_hash = hash_otp(code)
        record.expires_at = utcnow() + timedelta(minutes=settings.otp_minutes)
        record.consumed_at = None
        record.attempts = 0
        db.flush()
        notifications.deliver(
            user, "Your Annam passcode",
            f"Your passcode is {code}. It expires in {settings.otp_minutes} minutes.",
            ["email"],
        )
    # Always the same answer, so the endpoint reveals nothing about accounts.
    return {"detail": "If that address has an account, a passcode is on its way."}


@router.post("/otp/verify", response_model=TokenResponse)
def verify_otp_code(payload: OtpVerify, db: Session = Depends(get_db)):
    email = payload.email.lower().strip()
    record = db.execute(
        select(OneTimeCode).where(OneTimeCode.email == email,
                                  OneTimeCode.purpose == "login")
    ).scalar_one_or_none()
    invalid = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="That passcode is wrong or has expired.",
    )
    if record is None or record.consumed_at is not None:
        raise invalid
    if record.expires_at < utcnow():
        raise invalid
    if record.attempts >= MAX_OTP_ATTEMPTS:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many attempts. Request a new passcode.",
        )

    record.attempts += 1
    db.flush()
    if not verify_otp(payload.code.strip(), record.code_hash):
        raise invalid

    record.consumed_at = utcnow()
    user = db.execute(
        select(User).where(func.lower(User.email) == email)
    ).scalar_one_or_none()
    if user is None:
        raise invalid
    return _token_response(db, user)


@router.post("/refresh", response_model=TokenResponse)
def refresh(payload: RefreshRequest, db: Session = Depends(get_db)):
    import jwt as pyjwt
    try:
        claims = decode_token(payload.refresh_token, expected_type="refresh")
    except pyjwt.PyJWTError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="That refresh token is not valid.",
        )
    user = db.get(User, int(claims.get("sub", 0)))
    if user is None or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Account not available."
        )
    return _token_response(db, user)


@router.get("/me", response_model=TokenResponse)
def me(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Re issue tokens for the signed in user, used to rehydrate the app."""
    return _token_response(db, user)


# ------------------------------------------------------- profile and account
#
# Settings live here rather than in their own router because every one of
# them answers with the session the app already knows how to store, so the
# screen never has to stitch a half updated user together by hand.

MANAGER_ROLES = {
    UserRole.OWNER.value, UserRole.NGO_COORDINATOR.value, UserRole.ADMIN.value,
}


@router.patch("/me", response_model=TokenResponse, summary="Edit your own profile")
def update_profile(payload: ProfileUpdate, db: Session = Depends(get_db),
                   user: User = Depends(get_current_user)):
    if payload.full_name is not None:
        user.full_name = payload.full_name.strip()
    if payload.phone is not None:
        user.phone = payload.phone.strip() or None
    if payload.avatar is not None:
        user.avatar = payload.avatar or None
    db.flush()
    return _token_response(db, user)


@router.post("/password", response_model=TokenResponse,
             summary="Change your password")
def change_password(payload: PasswordChange, db: Session = Depends(get_db),
                    user: User = Depends(get_current_user)):
    if not user.password_hash or not verify_password(
        payload.current_password, user.password_hash
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="That is not your current password.",
        )
    if verify_password(payload.new_password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="The new password has to differ from the old one.",
        )
    user.password_hash = hash_password(payload.new_password)
    db.flush()
    return _token_response(db, user)


@router.patch("/organization", response_model=TokenResponse,
              summary="Edit your organisation profile")
def update_organization(payload: OrganizationUpdate, db: Session = Depends(get_db),
                        user: User = Depends(get_current_user)):
    """Owners and NGO coordinators keep their own tenant profile current.

    The fields here feed the matching engine: move the pin, widen the radius
    or tick cold storage and the next match run sees it.
    """
    if user.organization_id is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This account is not attached to an organisation.",
        )
    if user.role not in MANAGER_ROLES:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only an owner or coordinator can edit the organisation.",
        )
    organization = db.get(Organization, user.organization_id)
    if organization is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="That organisation no longer exists.",
        )

    changes = payload.model_dump(exclude_unset=True)
    for field, value in changes.items():
        if value is None and field in {"name"}:
            continue
        setattr(organization, field, value)
    db.flush()
    return _token_response(db, user)
