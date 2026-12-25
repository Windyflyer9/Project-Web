"""SQLAlchemy models. Import every model here so Alembic autogenerate sees it."""

from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    PrimaryKeyConstraint,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, validates

from app.db import Base


class User(Base):
    __tablename__ = "users"
    __table_args__ = (
        # Second line of defence: the database itself rejects mixed-case emails.
        CheckConstraint("email = lower(email)", name="ck_users_email_lowercase"),
        PrimaryKeyConstraint("id", name="pk_users"),
        UniqueConstraint("email", name="uq_users_email"),
    )

    id: Mapped[int] = mapped_column()
    # 320 = the maximum length of an email address (64 local part + @ + 255 domain).
    email: Mapped[str] = mapped_column(String(320))
    password_hash: Mapped[str] = mapped_column(String(255))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    @validates("email")
    def _normalize_email(self, _key: str, email: str) -> str:
        return email.strip().lower()

    def __repr__(self) -> str:
        return f"User(id={self.id!r}, email={self.email!r})"
