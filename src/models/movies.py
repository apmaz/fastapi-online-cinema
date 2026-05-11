import enum
from datetime import datetime
from decimal import Decimal
from typing import List
from uuid import uuid4

from sqlalchemy.dialects.mysql import VARCHAR

from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy import (
    Integer,
    UUID,
    Float,
    Text,
    ForeignKey,
    Table,
    Column,
    Numeric,
    UniqueConstraint,
    Enum,
    DateTime,
    func,
)
from src.models import Base

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from src.models import UserModel, CartItemModel, OrderItemModel


class GenreModel(Base):
    __tablename__ = "genres"

    id: Mapped[int] = mapped_column(
        Integer, primary_key=True, autoincrement=True, nullable=False
    )
    name: Mapped[str] = mapped_column(VARCHAR(100), unique=True, nullable=False)

    movies = relationship(
        "MovieModel",
        secondary="movie_genres",
        back_populates="genres",
    )

    def __repr__(self):
        return f"<GenreModel(id: {self.id}, name: {self.name})>"


movie_genres = Table(
    "movie_genres",
    Base.metadata,
    Column(
        "movie_id",
        ForeignKey("movies.id", ondelete="CASCADE"),
        nullable=False,
        primary_key=True,
    ),
    Column(
        "genre_id",
        ForeignKey("genres.id", ondelete="CASCADE"),
        nullable=False,
        primary_key=True,
    ),
)


class StarModel(Base):
    __tablename__ = "stars"

    id: Mapped[int] = mapped_column(
        Integer, primary_key=True, autoincrement=True, nullable=False
    )
    name: Mapped[str] = mapped_column(VARCHAR(100), unique=True, nullable=False)

    movies = relationship(
        "MovieModel",
        secondary="movie_stars",
        back_populates="stars",
    )

    def __repr__(self):
        return f"<StarModel(id: {self.id}, name: {self.name})>"


movie_stars = Table(
    "movie_stars",
    Base.metadata,
    Column(
        "movie_id",
        ForeignKey("movies.id", ondelete="CASCADE"),
        nullable=False,
        primary_key=True,
    ),
    Column(
        "star_id",
        ForeignKey("stars.id", ondelete="CASCADE"),
        nullable=False,
        primary_key=True,
    ),
)


class DirectorModel(Base):
    __tablename__ = "directors"

    id: Mapped[int] = mapped_column(
        Integer, primary_key=True, autoincrement=True, nullable=False
    )
    name: Mapped[str] = mapped_column(VARCHAR(100), unique=True, nullable=False)

    movies = relationship(
        "MovieModel",
        secondary="movie_directors",
        back_populates="directors",
    )

    def __repr__(self):
        return f"<DirectorModel(id: {self.id}, name: {self.name})>"


movie_directors = Table(
    "movie_directors",
    Base.metadata,
    Column(
        "movie_id",
        ForeignKey("movies.id", ondelete="CASCADE"),
        nullable=False,
        primary_key=True,
    ),
    Column(
        "director_id",
        ForeignKey("directors.id", ondelete="CASCADE"),
        nullable=False,
        primary_key=True,
    ),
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
    description: Mapped[str] = mapped_column(Text(250), nullable=False)
    price: Mapped[Decimal] = mapped_column(Numeric(10, 2))

    certification_id: Mapped[int] = mapped_column(
        ForeignKey("certifications.id"), nullable=False
    )
    certification: Mapped["CertificationModel"] = relationship(back_populates="movies")
    movie_reactions: Mapped[List["MovieReactionModel"]] = relationship(
        "MovieReactionModel",
        back_populates="movie",
        cascade="all, delete-orphan",
    )
    comments: Mapped[List["CommentModel"]] = relationship(
        "CommentModel",
        back_populates="movie",
        cascade="all, delete-orphan",
    )

    favorite_movies: Mapped[List["FavoriteMovieModel"]] = relationship(
        "FavoriteMovieModel", back_populates="movie", cascade="all, delete-orphan"
    )

    genres: Mapped[List[GenreModel]] = relationship(
        "GenreModel", secondary="movie_genres", back_populates="movies"
    )
    stars: Mapped[List[StarModel]] = relationship(
        "StarModel", secondary="movie_stars", back_populates="movies"
    )
    directors: Mapped[List[DirectorModel]] = relationship(
        "DirectorModel", secondary="movie_directors", back_populates="movies"
    )

    movie_ratings = relationship("RatingMovieModel", back_populates="movie")

    cart_items: Mapped[List["CartItemModel"]] = relationship(back_populates="movie")

    order_items: Mapped[List["OrderItemModel"]] = relationship(back_populates="movie")

    def __repr__(self):
        return f"<MovieModel(id: {self.id}, name: {self.name}, year: {self.year})>"


class ReactionEnum(str, enum.Enum):
    LIKE = "like"
    DISLIKE = "dislike"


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
    content: Mapped[str] = mapped_column(Text(400), nullable=False)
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

    user: Mapped["UserModel"] = relationship("UserModel", back_populates="comments")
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

    user: Mapped["UserModel"] = relationship(
        "UserModel", back_populates="comment_reactions"
    )
    comment: Mapped["CommentModel"] = relationship(
        "CommentModel", back_populates="comment_reactions"
    )

    value: Mapped[ReactionEnum] = mapped_column(Enum(ReactionEnum))

    ___table_args__ = (
        UniqueConstraint("user_id", "comment_id", name="unique_user_comment_reaction"),
    )

    def __repr__(self):
        return (
            f"<CommentReactionModel(id: {self.id}, "
            f"user_id: {self.user_id}, comment_id: {self.comment_id}, "
            f"value: {self.value})>"
        )


class FavoriteMovieModel(Base):
    __tablename__ = "favorite_movies"

    id: Mapped[int] = mapped_column(unique=True, primary_key=True, autoincrement=True)

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    movie_id: Mapped[int] = mapped_column(ForeignKey("movies.id", ondelete="CASCADE"))

    user: Mapped["UserModel"] = relationship(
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

    movie: Mapped["MovieModel"] = relationship(
        "MovieModel", back_populates="movie_ratings"
    )

    __table_args__ = (
        UniqueConstraint("user_id", "movie_id", name="unique_user_movie_rating"),
    )

    def __repr__(self):
        return f"<RatingMovieModel(id: {self.id}, user_id: {self.user_id}, movie_id: {self.movie_id}, rating: {self.rating})>"
