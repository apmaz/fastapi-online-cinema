from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy import (
    ForeignKey,
    UniqueConstraint,
    Enum,
)
from src.models import Base
from src.models.enums import ReactionEnum

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from src.models import (
        UserModel,
        MovieModel,
    )


class MovieReactionModel(Base):
    __tablename__ = "movie_reactions"

    id: Mapped[int] = mapped_column(
        autoincrement=True, primary_key=True, nullable=False
    )

    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    movie_id: Mapped[int] = mapped_column(
        ForeignKey("movies.id", ondelete="CASCADE"), nullable=False
    )

    user: Mapped["UserModel"] = relationship(
        "UserModel", back_populates="movie_reactions"
    )
    movie: Mapped["MovieModel"] = relationship(
        "MovieModel", back_populates="movie_reactions"
    )

    value: Mapped[ReactionEnum] = mapped_column(Enum(ReactionEnum))

    __table_args__ = (
        UniqueConstraint("user_id", "movie_id", name="unique_user_movie"),
    )

    def __repr__(self):
        return (
            f"<MovieReactionModel(id: {self.id}, "
            f"user_id: {self.user_id}, movie_id: {self.movie_id}, "
            f"value: {self.value})>"
        )
