from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

EMAIL_PATTERN = r"^[^@\s]+@[^@\s]+\.[^@\s]+$"


class ErrorBody(BaseModel):
    code: str
    message: str


class ErrorResponse(BaseModel):
    error: ErrorBody


class RegisterRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    email: str = Field(pattern=EMAIL_PATTERN, max_length=254)
    password: str = Field(min_length=8, max_length=128)


class RegisterResponse(BaseModel):
    user_id: str
    email: str


class LoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    email: str = Field(max_length=254)
    password: str = Field(max_length=128)


class TokenResponse(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"


class SessionOut(BaseModel):
    session_id: str
    location_id: str
    name: str
    starts_at: datetime
    ends_at: datetime
    price_cents: int


class LockerAvailability(BaseModel):
    locker_id: str
    size: Literal["small", "medium", "large"]
    available: bool


class AvailabilityResponse(BaseModel):
    session_id: str
    lockers: list[LockerAvailability]


class HoldRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    size: Literal["small", "medium", "large"]


class HoldResponse(BaseModel):
    hold_id: str
    locker_id: str
    status: Literal["HELD", "EXPIRED", "CONVERTED", "RELEASED"]
    expires_at: datetime
    # Added after v0.1 as an OPTIONAL response field, so old clients keep working (backward compatible).
    # Null until the hold has been checked out.
    payment_status: Literal["PENDING", "SUCCEEDED", "FAILED"] | None = None


class ReservationOut(BaseModel):
    reservation_id: str
    session_id: str
    locker_id: str
    status: Literal["CONFIRMED", "CANCELLED"]
    created_at: datetime


class CheckoutRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    # A test token for the mock payment provider: tok_ok, tok_declined or tok_flaky.
    payment_token: str = Field(default="tok_ok", min_length=1, max_length=100)


class CheckoutResponse(BaseModel):
    hold_id: str
    payment_status: Literal["PENDING", "SUCCEEDED", "FAILED"]


class HealthResponse(BaseModel):
    status: str
