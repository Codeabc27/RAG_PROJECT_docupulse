import uuid
from datetime import UTC, datetime

from sqlalchemy import Boolean, DateTime, String
from sqlalchemy.orm import Mapped, mapped_column

from docupulse.core.database import Base


class UserRecord(Base):
    """Registered user account for tenant-isolated document auditing.

    WHAT: Maps to the `users` database table.
    WHY: Every document and Q&A message is owned by a `UserRecord.id` so
    users can never read or delete each other's files.
    CONNECTION: Queried by `UserRepository` (`repositories/user_repo.py`) and
    referenced by foreign keys on `documents` and `qa_messages`.
    """

    __tablename__ = "users"

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid.uuid4())
    )
    email: Mapped[str] = mapped_column(
        String(255), unique=True, index=True, nullable=False
    )
    full_name: Mapped[str] = mapped_column(String(255), nullable=False)
    hashed_password: Mapped[str] = mapped_column(String(255), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        nullable=False,
    )
