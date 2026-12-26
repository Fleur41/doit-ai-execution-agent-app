import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, ForeignKey, Index, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Entity
from app.models.enums import Color


class Project(Entity):
    """Tasks that lead to the same goal."""

    __tablename__ = "projects"
    __table_args__ = (
        CheckConstraint("color IN ('violet','blue','green','orange','pink','red')", name="color"),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    name: Mapped[str] = mapped_column(String(80))
    color: Mapped[str] = mapped_column(String(8), default=Color.violet)
    deadline: Mapped[datetime | None]


# "Bakery launch" and "bakery launch" are the same project.
Index("uq_projects_user_name", Project.user_id, func.lower(Project.name), unique=True)
