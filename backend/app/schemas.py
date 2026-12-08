from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class AuthRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    email: str
    password: str = Field(min_length=6, max_length=200)
    college_id: str = Field(min_length=1, max_length=120)
    branch: str = Field(default="Undergraduate", max_length=120)


class LoginRequest(BaseModel):
    email: str
    password: str = Field(min_length=6, max_length=200)


class AuthResponse(BaseModel):
    token: str
    user: dict[str, Any]


class VerifyOtpRequest(BaseModel):
    email: str
    code: str = Field(min_length=6, max_length=6)


class ResendOtpRequest(BaseModel):
    email: str


class ListingCreate(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    category: str = Field(min_length=1, max_length=100)
    description: str = Field(min_length=1, max_length=5000)
    price: int = Field(ge=0)
    condition: str = Field(min_length=1, max_length=50)
    specs: dict[str, Any] = Field(default_factory=dict)
    pickup_location: str | None = Field(default=None, max_length=200)
    quantity_total: int = Field(default=1, ge=1, le=100)
    images: list[str] = Field(default_factory=list, max_length=5)

class ListingUpdate(BaseModel):
    quantity_available: int | None = Field(default=None, ge=1, le=100, strict=True)
    title: str | None = Field(default=None, max_length=200)
    description: str | None = Field(default=None, max_length=5000)
    price: int | None = Field(default=None, ge=0)
    category: str | None = Field(default=None, max_length=100)
    condition: str | None = Field(default=None, max_length=50)
    pickup_location: str | None = Field(default=None, max_length=200)
    status: str | None = None
    specs: dict[str, Any] | None = None
    images: list[str] | None = Field(default=None, max_length=5)


class SearchRequest(BaseModel):
    query: str = Field(min_length=1, max_length=500)
    college_id: str | None = None


class MessageCreate(BaseModel):
    text: str = Field(min_length=1, max_length=4000)


class TradeCreate(BaseModel):
    listing_id: str
    pickup_location: str = Field(min_length=1, max_length=200)
    quantity: int = Field(default=1, ge=1, le=100)
    scheduled_time: str | None = Field(default=None, max_length=100)


class TradeConfirm(BaseModel):
    # New PINs are 6 digits; 4 digits are still accepted for trades made before this change
    pin: str = Field(pattern=r"^\d{4,6}$")

class ProfileUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    branch: str | None = Field(default=None, max_length=120)
    year: int | None = Field(default=None, ge=1, le=10)
    semester: int | None = Field(default=None, ge=1, le=20)
    hostel: str | None = Field(default=None, max_length=200)
    avatar: str | None = Field(default=None, max_length=500)


class HealthResponse(BaseModel):
    status: str
    rag_indexed_listings: int | None
