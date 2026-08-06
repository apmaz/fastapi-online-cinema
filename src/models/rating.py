from datetime import datetime

from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy import (
    Integer,
    ForeignKey,
    UniqueConstraint,
    DateTime,
    func,
)
from src.models import Base, MovieModel


class RatingMovieModel(Base):
    __tablename__ = "movie_ratings"

    id: Mapped[int] = mapped_column(unique=True, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    movie_id: Mapped[int] = mapped_column(ForeignKey("movies.id", ondelete="CASCADE"))
    rating: Mapped[int] = mapped_column(Integer, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    movie: Mapped[MovieModel] = relationship(
        "MovieModel", back_populates="movie_ratings"
    )

    __table_args__ = (
        UniqueConstraint("user_id", "movie_id", name="unique_user_movie_rating"),
    )

    def __repr__(self):
        return (
            f"<RatingMovieModel(id: {self.id}, "
            f"user_id: {self.user_id}, "
            f"movie_id: {self.movie_id}, "
            f"rating: {self.rating})>"
        )
