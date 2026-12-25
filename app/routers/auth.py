from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.auth import hash_password
from app.db import get_db
from app.models import User
from app.schemas import RegisterRequest, UserOut

router = APIRouter(prefix="/auth", tags=["auth"])

EMAIL_TAKEN = "An account with this email already exists."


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
def register(body: RegisterRequest, db: Annotated[Session, Depends(get_db)]) -> User:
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
