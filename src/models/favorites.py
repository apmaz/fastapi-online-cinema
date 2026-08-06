from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy import ForeignKey, UniqueConstraint

from src.models import Base, UserModel

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from src.models import MovieModel


class FavoriteMovieModel(Base):
    __tablename__ = "favorite_movies"

    id: Mapped[int] = mapped_column(unique=True, primary_key=True, autoincrement=True)

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    movie_id: Mapped[int] = mapped_column(ForeignKey("movies.id", ondelete="CASCADE"))

    user: Mapped[UserModel] = relationship(
        "UserModel", back_populates="favorite_movies"
    )
    movie: Mapped["MovieModel"] = relationship(
        "MovieModel", back_populates="favorite_movies"
    )

    __table_args__ = (
        UniqueConstraint("user_id", "movie_id", name="unique_user_movie_favorite"),
    )

    def __repr__(self):
        return f"<FavoriteMovieModel(id: {self.id}, user_id: {self.user_id}, movie_id: {self.movie_id},)>"
