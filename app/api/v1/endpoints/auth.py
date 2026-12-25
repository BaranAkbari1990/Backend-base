from typing import Annotated

from fastapi import APIRouter, Depends, status
from fastapi.security import OAuth2PasswordRequestForm

from app.api.deps import AuthServiceDep, CurrentUser, UserServiceDep
from app.models.user import User
from app.schemas import Token, UserCreate, UserRead

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/register", response_model=UserRead, status_code=status.HTTP_201_CREATED)
async def register(payload: UserCreate, service: UserServiceDep) -> User:
    """Create a new account."""
    return await service.create(payload)


@router.post("/login", response_model=Token)
async def login(form: Annotated[OAuth2PasswordRequestForm, Depends()], auth: AuthServiceDep) -> Token:
    """Log in with email + password (form fields `username` and `password`). Returns a JWT."""
    return await auth.login(form.username, form.password)


@router.get("/me", response_model=UserRead)
async def me(current_user: CurrentUser) -> User:
    """The logged-in user's profile."""
    return current_user
