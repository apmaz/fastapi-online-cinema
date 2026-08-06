from sqlalchemy import Integer, VARCHAR, Table, Column, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column, relationship

from src.models import Base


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
