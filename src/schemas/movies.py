from typing import Optional
from pydantic import BaseModel


class GenreBaseSchema(BaseModel):
    name: str

    model_config = {
        "from_attributes": True,
    }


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


class StarBaseSchema(BaseModel):
    name: str

    model_config = {
        "from_attributes": True,
    }


class StarCreateRequestSchema(StarBaseSchema):
    pass


class StarCreateResponseSchema(StarBaseSchema):
    id: int


class StarUpdateRequestSchema(BaseModel):
    name: Optional[str] = None


class StarUpdateResponseSchema(StarBaseSchema):
    id: int


class StarItemSchema(StarBaseSchema):
    id: int

    model_config = {"from_attributes": True}


class StarListResponseSchema(BaseModel):
    stars: list[StarItemSchema]

    model_config = {"from_attributes": True}


class StarDetailSchema(StarBaseSchema):
    id: int


class DirectorBaseSchema(BaseModel):
    name: str

    model_config = {
        "from_attributes": True,
    }


class CertificationBaseSchema(BaseModel):
    name: str

    model_config = {
        "from_attributes": True,
    }
