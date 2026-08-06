from typing import Optional, List

from pydantic import field_validator, BaseModel

from src.schemas import MovieListItemSchema
from src.schemas.common import DirectorBaseSchema


class DirectorCreateRequestSchema(DirectorBaseSchema):
    pass

    @field_validator("name", mode="before")
    @classmethod
    def normalize_name(cls, value: str) -> str:
        return value.title()


class DirectorCreateResponseSchema(DirectorBaseSchema):
    id: int


class DirectorUpdateRequestSchema(BaseModel):
    name: Optional[str] = None

    @field_validator("name", mode="before")
    @classmethod
    def normalize_name(cls, value: str) -> str:
        return value.title()


class DirectorUpdateResponseSchema(DirectorBaseSchema):
    id: int


class DirectorItemSchema(DirectorBaseSchema):
    id: int
    movies_count: int

    model_config = {"from_attributes": True}


class DirectorListResponseSchema(BaseModel):
    directors: list[DirectorItemSchema]

    model_config = {"from_attributes": True}


class DirectorDetailResponseSchema(BaseModel):
    director_id: int
    director_name: str
    movies: List[MovieListItemSchema]

    model_config = {
        "from_attributes": True,
    }
