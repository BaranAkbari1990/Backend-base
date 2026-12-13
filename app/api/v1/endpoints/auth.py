from typing import Annotated

from fastapi import APIRouter, Depends, status
from fastapi.security import OAuth2PasswordRequestForm

from app.api.deps import AuthServiceDep, CurrentUser, UserServiceDep
from app.schemas import Token, UserCreate, UserRead

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/register", response_model=UserRead, status_code=status.HTTP_201_CREATED)
def register(payload: UserCreate, service: UserServiceDep):
    """Create a new account."""
    return service.create(payload)


@router.post("/login", response_model=Token)
def login(form: Annotated[OAuth2PasswordRequestForm, Depends()], auth: AuthServiceDep):
    """Log in with email + password (form fields `username` and `password`). Returns a JWT."""
    return auth.login(form.username, form.password)


@router.get("/me", response_model=UserRead)
def me(current_user: CurrentUser):
    """The logged-in user's profile."""
    return current_user
