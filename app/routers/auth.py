from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.auth import (
    NOT_LOGGED_IN,
    CurrentUser,
    burn_verify_time,
    end_session,
    hash_password,
    start_session,
    verify_password,
)
from app.db import get_db
from app.models import User
from app.schemas import LoginRequest, RegisterRequest, UserOut

router = APIRouter(prefix="/auth", tags=["auth"])

DB = Annotated[Session, Depends(get_db)]

EMAIL_TAKEN = "An account with this email already exists."
WRONG_CREDENTIALS = "Wrong email or password."


@router.post(
    "/register",
    status_code=status.HTTP_201_CREATED,
    response_model=UserOut,
    summary="Create an account",
    responses={
        status.HTTP_409_CONFLICT: {"description": EMAIL_TAKEN},
        status.HTTP_422_UNPROCESSABLE_CONTENT: {
            "description": "Invalid email (max 254 characters) or password (8 to 128 characters)."
        },
    },
)
def register(body: RegisterRequest, db: DB) -> User:
    # Sync endpoint on purpose: Argon2 is CPU-bound, so FastAPI runs it in a worker thread.
    user = User(email=body.email, password_hash=hash_password(body.password))

    if db.scalar(select(User.id).where(User.email == user.email)) is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, EMAIL_TAKEN)

    db.add(user)
    try:
        db.commit()
    except IntegrityError:
        # Two requests with the same email at the same time: the unique constraint decides.
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, EMAIL_TAKEN) from None
    db.refresh(user)
    return user


@router.post(
    "/login",
    response_model=UserOut,
    summary="Log in and set the session cookie",
    responses={status.HTTP_401_UNAUTHORIZED: {"description": WRONG_CREDENTIALS}},
)
def login(body: LoginRequest, request: Request, db: DB) -> User:
    user = db.scalar(select(User).where(User.email == body.email.strip().lower()))

    if user is None:
        burn_verify_time(body.password)
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, WRONG_CREDENTIALS)
    if not verify_password(user.password_hash, body.password):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, WRONG_CREDENTIALS)

    start_session(request, user.id)
    return user


@router.post(
    "/logout",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Log out and clear the session cookie",
)
def logout(request: Request) -> Response:
    # Idempotent: logging out without a session is also a 204.
    end_session(request)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get(
    "/me",
    response_model=UserOut,
    summary="The logged-in user",
    responses={status.HTTP_401_UNAUTHORIZED: {"description": NOT_LOGGED_IN}},
)
def me(user: CurrentUser) -> User:
    return user
