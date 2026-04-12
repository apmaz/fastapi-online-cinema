from typing import Optional
from pydantic import BaseModel


class GenreBaseSchema(BaseModel):
    name: str


class GenreCreateRequestSchema(GenreBaseSchema):
    pass


class GenreCreateResponseSchema(GenreBaseSchema):
    id: int


class GenreUpdateRequestSchema(BaseModel):
    name: Optional[str] = None


class GenreUpdateResponseSchema(GenreBaseSchema):
    id: int


class GenreItemSchema(GenreBaseSchema):
    id: int

    model_config = {"from_attributes": True}


class GenreListResponseSchema(BaseModel):
    genres: list[GenreItemSchema]

    model_config = {"from_attributes": True}


class GenreDetailSchema(GenreBaseSchema):
    id: int
