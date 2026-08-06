from datetime import datetime
from typing import Optional, List

from pydantic import BaseModel, Field, field_validator


class CommentCreateSchema(BaseModel):
    content: str = Field(min_length=1, max_length=400)
    parent_id: int | None = None

    @field_validator("content", mode="before")
    @classmethod
    def no_whitespace(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Content cannot be empty or whitespace")
        return value.strip()


class CommentUpdateSchema(BaseModel):
    content: str = Field(min_length=1, max_length=400)

    @field_validator("content", mode="before")
    @classmethod
    def no_whitespace(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Content cannot be empty or whitespace")
        return value.strip()

    model_config = {
        "from_attributes": True,
    }


class CommentDetailSchema(BaseModel):
    id: int
    content: str = Field(min_length=1, max_length=400)
    user_id: int
    movie_id: int
    created_at: datetime
    updated_at: datetime
    parent_id: int | None = None
    like_reaction: int = Field(default=0)
    dislike_reaction: int = Field(default=0)

    model_config = {
        "from_attributes": True,
    }


class CommentListResponseSchema(BaseModel):
    comments: List[CommentDetailSchema]
    prev_page: Optional[str]
    next_page: Optional[str]
    total_pages: int
    total_items: int

    model_config = {
        "from_attributes": True,
    }


class CommentReactionDetailSchema(BaseModel):
    id: int
    user_id: int
    comment_id: int
    value: str

    model_config = {
        "from_attributes": True,
    }
