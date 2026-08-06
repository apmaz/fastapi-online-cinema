from pydantic import BaseModel


class MovieReactionDetailSchema(BaseModel):
    id: int
    user_id: int
    movie_id: int
    value: str

    model_config = {
        "from_attributes": True,
    }
