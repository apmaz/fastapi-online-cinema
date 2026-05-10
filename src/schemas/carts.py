from datetime import datetime
from pydantic import BaseModel

from src.schemas.movies import GenreBaseSchema


class CartItemCreateResponseSchema(BaseModel):
    id: int
    cart_id: int
    movie_id: int
    added_at: datetime

    model_config = {
        "from_attributes": True,
    }


class CartItemSchema(BaseModel):
    id: int
    name: str
    price: float
    year: int
    genres: list[GenreBaseSchema]

    model_config = {
        "from_attributes": True,
    }


class CartItemListSchema(BaseModel):
    items: list[CartItemSchema]

    model_config = {
        "from_attributes": True,
    }
