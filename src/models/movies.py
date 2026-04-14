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
)

from src.models.base import Base


class GenreModel(Base):
    __tablename__ = "genres"

    id: Mapped[int] = mapped_column(
        Integer, primary_key=True, autoincrement=True, nullable=False
    )
    name: Mapped[str] = mapped_column(VARCHAR(100), unique=True, nullable=False)

    def __repr__(self):
        return f"<GenreModel(id: {self.id}, name: {self.name})>"


MoviesGenresModel = Table(
    "movies_genres",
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

    def __repr__(self):
        return f"<StarModel(id: {self.id}, name: {self.name})>"


MoviesStarModel = Table(
    "movies_stars",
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

    def __repr__(self):
        return f"<DirectorModel(id: {self.id}, name: {self.name})>"


MoviesDirectorsModel = Table(
    "movies_directors",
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

    genres: Mapped[List[GenreModel]] = relationship(secondary="movies_genres")
    stars: Mapped[List[StarModel]] = relationship(secondary="movies_stars")
    directors: Mapped[List[DirectorModel]] = relationship(secondary="movies_directors")

    def __repr__(self):
        return f"<MovieModel(id: {self.id}, name: {self.name}, year: {self.year})>"
