from typing import Optional, List
from pydantic import BaseModel, field_validator
from src.schemas.common import GenreBaseSchema
from src.schemas import MovieListItemSchema


class GenreCreateRequestSchema(GenreBaseSchema):
    pass

    @field_validator("name", mode="before")
    @classmethod
    def normalize_name(cls, value: str) -> str:
        return value.title()


class GenreCreateResponseSchema(GenreBaseSchema):
    id: int


class GenreUpdateRequestSchema(BaseModel):
    name: Optional[str] = None

    @field_validator("name", mode="before")
    @classmethod
    def normalize_name(cls, value: str) -> str:
        return value.title()


class GenreUpdateResponseSchema(GenreBaseSchema):
    id: int


class GenreItemSchema(GenreBaseSchema):
    id: int
    movies_count: int

    model_config = {"from_attributes": True}


class GenreListResponseSchema(BaseModel):
    genres: list[GenreItemSchema]

    model_config = {"from_attributes": True}


class GenreDetailResponseSchema(BaseModel):
    genre_id: int
    genre_name: str
    movies: List[MovieListItemSchema]

    model_config = {
        "from_attributes": True,
    }
