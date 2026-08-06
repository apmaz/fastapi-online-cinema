from sqlalchemy import Integer, VARCHAR, Table, Column, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column, relationship

from src.models import Base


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
