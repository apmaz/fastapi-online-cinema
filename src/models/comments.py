from datetime import datetime
from typing import List

from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy import (
    ForeignKey,
    UniqueConstraint,
    Enum,
    DateTime,
    func,
    String,
)

from src.models import Base, UserModel
from src.models.enums import ReactionEnum

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from src.models import MovieModel


class CommentModel(Base):
    __tablename__ = "comments"

    id: Mapped[int] = mapped_column(
        primary_key=True, autoincrement=True, nullable=False
    )
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    movie_id: Mapped[int] = mapped_column(
        ForeignKey("movies.id", ondelete="CASCADE"), nullable=False
    )
    content: Mapped[str] = mapped_column(String(400), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )
    parent_id: Mapped[int | None] = mapped_column(
        ForeignKey("comments.id", ondelete="CASCADE"), nullable=True
    )

    user: Mapped[UserModel] = relationship("UserModel", back_populates="comments")
    movie: Mapped["MovieModel"] = relationship("MovieModel", back_populates="comments")

    comment_reactions: Mapped[List["CommentReactionModel"]] = relationship(
        "CommentReactionModel",
        back_populates="comment",
        cascade="all, delete-orphan",
    )

    def __repr__(self):
        return (
            f"<CommentModel(id: {self.id}, "
            f"user_id: {self.user_id}, movie_id: {self.movie_id}, "
            f"created_at: {self.created_at}, content: {self.content})>"
        )


class CommentReactionModel(Base):
    __tablename__ = "comment_reactions"

    id: Mapped[int] = mapped_column(
        primary_key=True, autoincrement=True, nullable=False
    )

    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    comment_id: Mapped[int] = mapped_column(
        ForeignKey("comments.id", ondelete="CASCADE"), nullable=False
    )

    user: Mapped[UserModel] = relationship(
        "UserModel", back_populates="comment_reactions"
    )
    comment: Mapped[CommentModel] = relationship(
        "CommentModel", back_populates="comment_reactions"
    )

    value: Mapped[ReactionEnum] = mapped_column(Enum(ReactionEnum))

    __table_args__ = (
        UniqueConstraint("user_id", "comment_id", name="unique_user_comment_reaction"),
    )

    def __repr__(self):
        return (
            f"<CommentReactionModel(id: {self.id}, "
            f"user_id: {self.user_id}, comment_id: {self.comment_id}, "
            f"value: {self.value})>"
        )
