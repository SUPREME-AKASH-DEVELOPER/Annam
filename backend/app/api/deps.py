"""Request dependencies: who is calling, and what they may touch.

Tenant isolation is enforced here rather than in each route. A handler that
forgets to filter by organisation still cannot reach another tenant's rows,
because it never receives an id it is not entitled to.
"""
from __future__ import annotations

from typing import Optional

import jwt
from fastapi import Depends, HTTPException, Query, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.security import decode_token
from app.db.session import get_db
from app.models.enums import OrgKind, UserRole
from app.models.organization import Organization, User

bearer_scheme = HTTPBearer(auto_error=False, description="JWT access token")

CREDENTIALS_ERROR = HTTPException(
    status_code=status.HTTP_401_UNAUTHORIZED,
    detail="Not signed in, or the session has expired.",
    headers={"WWW-Authenticate": "Bearer"},
)


def get_current_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    if credentials is None or not credentials.credentials:
        raise CREDENTIALS_ERROR
    try:
        payload = decode_token(credentials.credentials, expected_type="access")
    except jwt.ExpiredSignatureError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Your session has expired. Please sign in again.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    except jwt.PyJWTError:
        raise CREDENTIALS_ERROR

    try:
        user_id = int(payload.get("sub", ""))
    except (TypeError, ValueError):
        raise CREDENTIALS_ERROR

    user = db.get(User, user_id)
    if user is None or not user.is_active:
        raise CREDENTIALS_ERROR
    return user


def get_current_organization(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Organization:
    if user.organization_id is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This account is not attached to an organisation.",
        )
    organization = db.get(Organization, user.organization_id)
    if organization is None or not organization.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This organisation is no longer active.",
        )
    return organization


def require_kind(*kinds: str):
    """Guard a route to one or more organisation kinds."""
    allowed = {str(k) for k in kinds}

    def guard(organization: Organization = Depends(get_current_organization),
              user: User = Depends(get_current_user)) -> Organization:
        if user.role == UserRole.ADMIN.value:
            return organization
        if organization.kind not in allowed:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=(
                    f"This is a {', '.join(sorted(allowed))} endpoint and you are "
                    f"signed in as {organization.kind}."
                ),
            )
        return organization

    return guard


require_business = require_kind(OrgKind.BUSINESS.value)
require_ngo = require_kind(OrgKind.NGO.value)
require_any_org = require_kind(
    OrgKind.BUSINESS.value, OrgKind.NGO.value, OrgKind.RECOVERY_PARTNER.value
)


def require_admin(user: User = Depends(get_current_user)) -> User:
    if user.role != UserRole.ADMIN.value:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Administrator access is required for this operation.",
        )
    return user


class Pagination:
    def __init__(self,
                 limit: int = Query(default=50, ge=1, le=200),
                 offset: int = Query(default=0, ge=0, le=100_000)):
        self.limit = limit
        self.offset = offset
