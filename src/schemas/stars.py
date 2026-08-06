from typing import Optional, List

from pydantic import field_validator, BaseModel

from src.schemas import MovieListItemSchema
from src.schemas.common import StarBaseSchema


class StarCreateRequestSchema(StarBaseSchema):
    pass

    @field_validator("name", mode="before")
    @classmethod
    def normalize_name(cls, value: str) -> str:
        return value.title()


class StarCreateResponseSchema(StarBaseSchema):
    id: int


class StarUpdateRequestSchema(BaseModel):
    name: Optional[str] = None

    @field_validator("name", mode="before")
    @classmethod
    def normalize_name(cls, value: str) -> str:
        return value.title()


class StarUpdateResponseSchema(StarBaseSchema):
    id: int


class StarItemSchema(StarBaseSchema):
    id: int
    movies_count: int

    model_config = {"from_attributes": True}


class StarListResponseSchema(BaseModel):
    stars: list["StarItemSchema"]


class StarDetailResponseSchema(BaseModel):
    star_id: int
    star_name: str
    movies: List[MovieListItemSchema]

    model_config = {
        "from_attributes": True,
    }
