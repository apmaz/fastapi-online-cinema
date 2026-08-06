from datetime import datetime
from pydantic import BaseModel, Field


class RatingBaseSchema(BaseModel):
    rating: int = Field(..., ge=1, le=10)


class RatingCreateRequestSchema(RatingBaseSchema):
    pass


class RatingCreateResponseSchema(BaseModel):
    id: int
    user_id: int
    movie_id: int
    rating: int = Field(..., ge=1, le=10)
    created_at: datetime
    updated_at: datetime


    model_config = {
        "from_attributes": True,
    }


class RatingUpdateRequestSchema(RatingBaseSchema):
    pass


class RatingUpdateResponseSchema(BaseModel):
    id: int
    user_id: int
    movie_id: int
    rating: int = Field(..., ge=1, le=10)
    created_at: datetime
    updated_at: datetime

    model_config = {
        "from_attributes": True,
    }
