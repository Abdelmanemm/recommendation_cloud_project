"""Registration, login, and the authenticated-user dependency shared with B2."""

import os
from datetime import datetime, timedelta, timezone
from typing import Annotated, Literal

import jwt
from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, EmailStr, Field, field_validator
from pwdlib import PasswordHash

from api import accounts

router = APIRouter()
passwords = PasswordHash.recommended()
dummy_hash = passwords.hash("dummy-password-for-missing-accounts")
bearer = HTTPBearer(auto_error=False)
TOKEN_ISSUER = "rec-cloud"
TOKEN_TTL = timedelta(hours=1)

# Sign-up accepts only the values of the dataset users' demographics (D4,
# data/generate_demographics.py), so a new user falls into the same groups as
# the users the demographic model (M1) was trained on. tests/test_b2_api.py
# checks that these lists stay equal to D4's.
AGE_GROUPS = ("18-24", "25-34", "35-44", "45+")
GENDERS = ("female", "male", "other")
CITIES = (
    "Cairo", "Alexandria", "Giza", "Ismailia", "Mansoura",
    "Tanta", "Port Said", "Suez", "Assiut", "Luxor",
)


def _canonical(value, allowed):
    """The allowed value that matches `value`, ignoring case and outer spaces."""
    if isinstance(value, str):
        wanted = " ".join(value.split()).casefold()
        for option in allowed:
            if option.casefold() == wanted:
                return option
    return value  # not allowed: the Literal type rejects it with a clear message


class Registration(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    age_group: Literal[AGE_GROUPS]
    gender: Literal[GENDERS]
    city: Literal[CITIES]

    @field_validator("age_group", "gender", "city", mode="before")
    @classmethod
    def match_allowed_value(cls, value, info):
        allowed = {"age_group": AGE_GROUPS, "gender": GENDERS, "city": CITIES}[info.field_name]
        return _canonical(value, allowed)


class Login(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class AccessToken(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user_id: int


class RatingInput(BaseModel):
    rating: int = Field(ge=1, le=5, strict=True)


def signing_key():
    key = os.environ.get("AUTH_SECRET_KEY", "")
    if len(key.encode("utf-8")) < 32:
        raise RuntimeError("Set AUTH_SECRET_KEY to a random secret of at least 32 bytes")
    return key


def token_for(user_id, key):
    now = datetime.now(timezone.utc)
    token = jwt.encode(
        {"sub": str(user_id), "iss": TOKEN_ISSUER, "iat": now, "exp": now + TOKEN_TTL},
        key,
        algorithm="HS256",
    )
    return AccessToken(access_token=token, user_id=user_id)


def unauthorized(detail="Invalid or expired token"):
    return HTTPException(status_code=401, detail=detail, headers={"WWW-Authenticate": "Bearer"})


def get_current_user_id(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
    key: Annotated[str, Depends(signing_key)],
) -> int:
    if credentials is None:
        raise unauthorized()
    try:
        claims = jwt.decode(
            credentials.credentials,
            key,
            algorithms=["HS256"],
            issuer=TOKEN_ISSUER,
            options={"require": ["sub", "iss", "iat", "exp"]},
        )
        user_id = int(claims["sub"])
        if user_id > 0:
            return user_id
    except (jwt.InvalidTokenError, ValueError, TypeError):
        pass
    raise unauthorized()


def get_optional_user_id(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
) -> int | None:
    """The user id when a Bearer token is sent, None for a guest. A bad token is still 401."""
    if credentials is None:
        return None
    return get_current_user_id(credentials, signing_key())


def admin_emails():
    return {e.strip().casefold() for e in os.environ.get("ADMIN_EMAILS", "").split(",") if e.strip()}


def require_admin(user_id: Annotated[int, Depends(get_current_user_id)]) -> int:
    """Only accounts whose email is listed in ADMIN_EMAILS (comma-separated) pass."""
    allowed = admin_emails()
    email = accounts.account_email(user_id) if allowed else None
    if email is None or email not in allowed:
        raise HTTPException(status_code=403, detail="Admin access required")
    return user_id


@router.get("/signup-options")
def signup_options():
    """The values the sign-up form may send for age_group, gender and city."""
    return {"age_group": list(AGE_GROUPS), "gender": list(GENDERS), "city": list(CITIES)}


@router.post("/register", status_code=201, response_model=AccessToken)
def register(payload: Registration, key: Annotated[str, Depends(signing_key)]):
    try:
        user_id = accounts.create_account(
            payload.email.casefold(), passwords.hash(payload.password),
            payload.age_group, payload.gender, payload.city,
        )
    except accounts.DuplicateEmail:
        raise HTTPException(status_code=409, detail="Email already registered") from None
    return token_for(user_id, key)


@router.post("/login", response_model=AccessToken)
def login(payload: Login, key: Annotated[str, Depends(signing_key)]):
    account = accounts.find_account(payload.email.casefold())
    password_hash = account[1] if account else dummy_hash
    if not passwords.verify(payload.password, password_hash) or account is None:
        raise unauthorized("Invalid email or password")
    return token_for(account[0], key)


@router.put("/items/{item_id}/rating")
def rate_item(
    item_id: int,
    payload: RatingInput,
    user_id: Annotated[int, Depends(get_current_user_id)],
):
    try:
        timestamp = accounts.save_rating(user_id, item_id, payload.rating)
    except accounts.UnknownAccount:
        raise unauthorized() from None
    if timestamp is None:
        raise HTTPException(status_code=404, detail="Item not found")
    return {"user_id": user_id, "item_id": item_id, "rating": payload.rating, "time": timestamp}
