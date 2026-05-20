from datetime import datetime
from decimal import Decimal
from typing import Optional, List

from pydantic import BaseModel, Field, field_validator


class DirectorBaseSchema(BaseModel):
    name: str

    model_config = {
        "from_attributes": True,
    }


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
    movies: list[DirectorItemSchema]

    model_config = {"from_attributes": True}


class DirectorDetailResponseSchema(BaseModel):
    director_id: int
    director_name: str
    movies: List["MovieListItemSchema"]
    prev_page: Optional[str]
    next_page: Optional[str]
    total_pages: int
    total_items: int

    model_config = {
        "from_attributes": True,
    }


class GenreBaseSchema(BaseModel):
    name: str

    model_config = {
        "from_attributes": True,
    }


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
    movies: list[GenreItemSchema]

    model_config = {"from_attributes": True}


class GenreDetailResponseSchema(BaseModel):
    genre_id: int
    genre_name: str
    movies: List["MovieListItemSchema"]
    prev_page: Optional[str]
    next_page: Optional[str]
    total_pages: int
    total_items: int

    model_config = {
        "from_attributes": True,
    }


class StarBaseSchema(BaseModel):
    name: str

    model_config = {
        "from_attributes": True,
    }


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
    movies: list["StarItemSchema"]


class StarDetailResponseSchema(BaseModel):
    star_id: int
    star_name: str
    movies: List["MovieListItemSchema"]
    prev_page: Optional[str]
    next_page: Optional[str]
    total_pages: int
    total_items: int

    model_config = {
        "from_attributes": True,
    }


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


class MovieBaseSchema(BaseModel):
    name: str = Field(..., max_length=250)
    year: int = Field(..., ge=1900)
    time: int = Field(..., gt=0)
    imdb: float = Field(..., ge=1, le=10)
    votes: int = Field(..., gt=0)
    meta_score: Optional[float] = Field(None, gt=0, le=100)
    gross: Optional[float] = None
    description: str = Field(..., max_length=250)
    price: Decimal = Field(..., ge=0.0)

    @field_validator("name", mode="before")
    @classmethod
    def normalize_name(cls, value: str) -> str:
        return value.capitalize()

    @field_validator("description", mode="before")
    @classmethod
    def normalize_description(cls, value: str) -> str:
        return value.capitalize()


class MovieCreateSchema(MovieBaseSchema):
    certification: str = Field(..., max_length=100)
    genres: list[str]
    stars: list[str]
    directors: list[str]

    @field_validator("certification", mode="before")
    @classmethod
    def normalize_certification(cls, value: str) -> str:
        return value.upper()

    @field_validator("genres", "stars", "directors", mode="before")
    @classmethod
    def normalize_list_fields(cls, value: List[str]) -> List[str]:
        return [item.title() for item in value]

    model_config = {
        "from_attributes": True,
    }


class MovieUpdateSchema(BaseModel):
    name: str = Field(None, max_length=250)
    year: int = Field(None, ge=1900)
    time: int = Field(None, gt=0)
    imdb: float = Field(None, ge=1, le=10)
    votes: int = Field(None, gt=0)
    meta_score: Optional[float] = Field(None, gt=0, le=100)
    gross: Optional[float] = None
    description: str = Field(None, max_length=250)
    price: Decimal = Field(None, ge=0.0)

    @field_validator("name", mode="before")
    @classmethod
    def normalize_name(cls, value: str) -> str:
        return value.capitalize()

    @field_validator("description", mode="before")
    @classmethod
    def normalize_description(cls, value: str) -> str:
        return value.capitalize()

    model_config = {
        "from_attributes": True,
    }


class MovieDetailSchema(MovieBaseSchema):
    id: int
    like_reaction: int = Field(default=0)
    dislike_reaction: int = Field(default=0)
    average_rating: int = Field(default=0)
    certification: CertificationBaseSchema
    genres: list[GenreBaseSchema]
    stars: list[StarBaseSchema]
    directors: list[DirectorBaseSchema]

    model_config = {
        "from_attributes": True,
    }


class MovieListItemSchema(MovieBaseSchema):
    id: int
    stars: list[StarBaseSchema]
    directors: list[DirectorBaseSchema]
    genres: list[GenreBaseSchema]

    model_config = {
        "from_attributes": True,
    }


class MovieListResponseSchema(BaseModel):
    movies: List[MovieListItemSchema]
    prev_page: Optional[str]
    next_page: Optional[str]
    total_pages: int
    total_items: int

    model_config = {
        "from_attributes": True,
    }


class MovieShortSchema(BaseModel):
    name: str

    model_config = {"from_attributes": True}


class MovieReactionDetailSchema(BaseModel):
    id: int
    user_id: int
    movie_id: int
    value: str

    model_config = {
        "from_attributes": True,
    }


class MessageSchema(BaseModel):
    message: str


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
