from sqlalchemy import Integer, VARCHAR, Table, Column, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column, relationship

from src.models import Base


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
