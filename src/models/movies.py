from decimal import Decimal
from typing import List
from uuid import uuid4

from sqlalchemy.dialects.mysql import VARCHAR

from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy import (
    Integer,
    UUID,
    Float,
    ForeignKey,
    Numeric,
    String,
)

from src.models.reactions import MovieReactionModel
from src.models.favorites import FavoriteMovieModel
from src.models import Base
from src.models.comments import CommentModel

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from src.models import (
        CartItemModel,
        OrderItemModel,
        GenreModel,
        StarModel,
        DirectorModel,
    )


class CertificationModel(Base):
    __tablename__ = "certifications"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(VARCHAR(100), unique=True, nullable=False)

    movies: Mapped[List["MovieModel"]] = relationship(back_populates="certification")

    def __repr__(self):
        return f"<CertificationModel(id: {self.id}, name: {self.name})>"


class MovieModel(Base):
    __tablename__ = "movies"

    id: Mapped[int] = mapped_column(
        Integer, primary_key=True, autoincrement=True, nullable=False
    )
    uuid: Mapped[str] = mapped_column(UUID(as_uuid=True), nullable=False, default=uuid4)
    name: Mapped[str] = mapped_column(VARCHAR(250), unique=True, nullable=False)
    year: Mapped[int] = mapped_column(Integer, nullable=False)
    time: Mapped[int] = mapped_column(Integer, nullable=False)
    imdb: Mapped[float] = mapped_column(Float, nullable=False)
    votes: Mapped[int] = mapped_column(Integer, nullable=False)
    meta_score: Mapped[float | None] = mapped_column(Float)
    gross: Mapped[float | None] = mapped_column(Float)
    description: Mapped[str] = mapped_column(String(250), nullable=False)
    price: Mapped[Decimal] = mapped_column(Numeric(10, 2))

    certification_id: Mapped[int] = mapped_column(
        ForeignKey("certifications.id"), nullable=False
    )
    certification: Mapped["CertificationModel"] = relationship(back_populates="movies")
    movie_reactions: Mapped[List[MovieReactionModel]] = relationship(
        "MovieReactionModel",
        back_populates="movie",
        cascade="all, delete-orphan",
    )
    comments: Mapped[List[CommentModel]] = relationship(
        "CommentModel",
        back_populates="movie",
        cascade="all, delete-orphan",
    )

    favorite_movies: Mapped[List[FavoriteMovieModel]] = relationship(
        "FavoriteMovieModel", back_populates="movie", cascade="all, delete-orphan"
    )

    genres: Mapped[List["GenreModel"]] = relationship(
        "GenreModel", secondary="movie_genres", back_populates="movies"
    )
    stars: Mapped[List["StarModel"]] = relationship(
        "StarModel", secondary="movie_stars", back_populates="movies"
    )
    directors: Mapped[List["DirectorModel"]] = relationship(
        "DirectorModel", secondary="movie_directors", back_populates="movies"
    )

    movie_ratings = relationship("RatingMovieModel", back_populates="movie")

    cart_items: Mapped[List["CartItemModel"]] = relationship(back_populates="movie")

    order_items: Mapped[List["OrderItemModel"]] = relationship(back_populates="movie")

    def __repr__(self):
        return f"<MovieModel(id: {self.id}, name: {self.name}, year: {self.year})>"
