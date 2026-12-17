import uuid
from datetime import datetime
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.core.config import get_settings
from backend.core.rate_limit import rate_limit
from backend.core.security import create_access_token, get_current_user, hash_password, verify_password
from backend.database.database import get_db
from backend.database.models import UserModel

router = APIRouter(prefix="/auth", tags=["auth"])


class RegisterPayload(BaseModel):
    email: str = Field(..., min_length=3, max_length=256)
    name: str = Field(..., min_length=1, max_length=128)
    password: str = Field(..., min_length=6, max_length=128)


class LoginPayload(BaseModel):
    email: str = Field(..., min_length=3, max_length=256)
    password: str = Field(..., min_length=1, max_length=128)


class UserPublic(BaseModel):
    id: str
    email: str
    name: str


class AuthResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserPublic


@router.post("/register", response_model=AuthResponse, dependencies=[Depends(rate_limit(strict=True))])
async def register_user(payload: RegisterPayload, db: AsyncSession = Depends(get_db)):
    email = payload.email.strip().lower()
    if "@" not in email or "." not in email.split("@")[-1]:
        raise HTTPException(status_code=400, detail="Invalid email address format")

    existing = (await db.execute(select(UserModel).where(UserModel.email == email))).scalars().first()
    if existing:
        raise HTTPException(status_code=409, detail="An account with this email already exists")

    user = UserModel(
        id=str(uuid.uuid4()),
        email=email,
        name=payload.name.strip(),
        hashed_password=hash_password(payload.password),
        is_active=True,
        created_at=datetime.utcnow(),
    )
    db.add(user)
    await db.commit()
    await db.refresh(user)

    token = create_access_token(user.id, user.email)
    return AuthResponse(access_token=token, user=UserPublic(id=user.id, email=user.email, name=user.name))


@router.post("/login", response_model=AuthResponse, dependencies=[Depends(rate_limit(strict=True))])
async def login_user(payload: LoginPayload, db: AsyncSession = Depends(get_db)):
    email = payload.email.strip().lower()
    user = (await db.execute(select(UserModel).where(UserModel.email == email))).scalars().first()
    if not user or not verify_password(payload.password, user.hashed_password):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password")
    if not user.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="User account is disabled")

    token = create_access_token(user.id, user.email)
    return AuthResponse(access_token=token, user=UserPublic(id=user.id, email=user.email, name=user.name))


@router.post("/demo", response_model=AuthResponse)
async def demo_login(db: AsyncSession = Depends(get_db)):
    settings = get_settings()
    if settings.APP_ENV == "production":
        raise HTTPException(status_code=403, detail="Demo auto-login is disabled in production.")

    demo_email = "demo@jobscout.local"
    user = (await db.execute(select(UserModel).where(UserModel.email == demo_email))).scalars().first()
    if not user:
        user = UserModel(
            id=str(uuid.uuid4()),
            email=demo_email,
            name="Demo Candidate",
            hashed_password=hash_password("demo-local-password"),
            is_active=True,
            created_at=datetime.utcnow(),
        )
        db.add(user)
        await db.commit()
        await db.refresh(user)

    token = create_access_token(user.id, user.email)
    return AuthResponse(access_token=token, user=UserPublic(id=user.id, email=user.email, name=user.name))


@router.get("/me", response_model=UserPublic)
async def get_me(current_user: UserModel = Depends(get_current_user)):
    return UserPublic(id=current_user.id, email=current_user.email, name=current_user.name)
