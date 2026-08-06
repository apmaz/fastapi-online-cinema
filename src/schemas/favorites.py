from typing import Optional, List
from pydantic import BaseModel
from src.schemas import MovieListItemSchema


class FavoriteCreateResponseSchema(BaseModel):
    id: int
    movie_id: int
    user_id: int

    model_config = {
        "from_attributes": True,
    }


class FavoriteListResponseSchema(BaseModel):
    favorites: List[MovieListItemSchema]
    prev_page: Optional[str]
    next_page: Optional[str]
    total_pages: int
    total_items: int

    model_config = {
        "from_attributes": True,
    }
