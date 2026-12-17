from __future__ import annotations

from datetime import datetime
from typing import Dict, List, Literal, Optional

from pydantic import BaseModel, EmailStr, Field, field_validator

from app.models.enums import OrgKind, UserRole
from app.schemas.common import ORMModel


class OrganizationIn(BaseModel):
    name: str = Field(min_length=2, max_length=160)
    kind: OrgKind
    subtype: Optional[str] = Field(default=None, max_length=48)
    address: Optional[str] = Field(default=None, max_length=400)
    city: Optional[str] = Field(default=None, max_length=80)
    pincode: Optional[str] = Field(default=None, max_length=12)
    latitude: Optional[float] = Field(default=None, ge=-90, le=90)
    longitude: Optional[float] = Field(default=None, ge=-180, le=180)
    phone: Optional[str] = Field(default=None, max_length=24)
    accepted_categories: List[str] = Field(default_factory=list)
    daily_capacity_meals: int = Field(default=0, ge=0, le=1_000_000)
    has_cold_storage: bool = False
    has_own_transport: bool = False
    service_radius_km: float = Field(default=10.0, gt=0, le=200)
    storage_capacity_units: int = Field(default=0, ge=0)
    operating_hours: Optional[Dict[str, List[str]]] = None


class OrganizationOut(ORMModel):
    id: int
    name: str
    kind: str
    subtype: Optional[str] = None
    address: Optional[str] = None
    city: Optional[str] = None
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    phone: Optional[str] = None
    accepted_categories: Optional[List[str]] = None
    daily_capacity_meals: int = 0
    has_cold_storage: bool = False
    has_own_transport: bool = False
    service_radius_km: float = 10.0
    reliability_score: float = 0.8
    is_verified: bool = False
    is_active: bool = True


class RegisterRequest(BaseModel):
    full_name: str = Field(min_length=2, max_length=120)
    email: EmailStr
    password: str = Field(min_length=8, max_length=200)
    phone: Optional[str] = Field(default=None, max_length=24)
    role: Optional[UserRole] = None
    organization: OrganizationIn

    @field_validator("password")
    @classmethod
    def _strength(cls, value: str) -> str:
        if value.isdigit() or value.isalpha():
            raise ValueError("Use at least one letter and one number.")
        return value


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class OtpRequest(BaseModel):
    email: EmailStr


class OtpVerify(BaseModel):
    email: EmailStr
    code: str = Field(min_length=4, max_length=8)


class RefreshRequest(BaseModel):
    refresh_token: str


class UserOut(ORMModel):
    id: int
    email: str
    full_name: str
    role: str
    phone: Optional[str] = None
    avatar: Optional[str] = None
    organization_id: Optional[int] = None
    is_active: bool = True
    last_login_at: Optional[datetime] = None


class ProfileUpdate(BaseModel):
    """What a person may change about themselves."""
    full_name: Optional[str] = Field(default=None, min_length=2, max_length=120)
    phone: Optional[str] = Field(default=None, max_length=24)
    # An empty string clears the character and brings the initials back.
    avatar: Optional[Literal[
        "", "chef", "baker", "farmer", "volunteer", "grocer", "driver",
    ]] = None


class PasswordChange(BaseModel):
    current_password: str = Field(min_length=1, max_length=200)
    new_password: str = Field(min_length=8, max_length=200)

    @field_validator("new_password")
    @classmethod
    def _strength(cls, value: str) -> str:
        if value.isdigit() or value.isalpha():
            raise ValueError("Use at least one letter and one number.")
        return value


class OrganizationUpdate(BaseModel):
    """The tenant profile a manager may edit. Kind never changes here."""
    name: Optional[str] = Field(default=None, min_length=2, max_length=160)
    subtype: Optional[str] = Field(default=None, max_length=48)
    address: Optional[str] = Field(default=None, max_length=400)
    city: Optional[str] = Field(default=None, max_length=80)
    pincode: Optional[str] = Field(default=None, max_length=12)
    latitude: Optional[float] = Field(default=None, ge=-90, le=90)
    longitude: Optional[float] = Field(default=None, ge=-180, le=180)
    phone: Optional[str] = Field(default=None, max_length=24)
    contact_email: Optional[EmailStr] = None
    accepted_categories: Optional[List[str]] = None
    daily_capacity_meals: Optional[int] = Field(default=None, ge=0, le=1_000_000)
    has_cold_storage: Optional[bool] = None
    has_own_transport: Optional[bool] = None
    service_radius_km: Optional[float] = Field(default=None, gt=0, le=200)
    storage_capacity_units: Optional[int] = Field(default=None, ge=0)
    fssai_licence: Optional[str] = Field(default=None, max_length=32)


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int
    user: UserOut
    organization: Optional[OrganizationOut] = None
