from datetime import date

from pydantic import BaseModel

from src.models import GenderEnum


class UserProfileResponseSchema(BaseModel):
    id: int
    first_name: str | None
    last_name: str | None
    date_of_birth: date | None
    gender: GenderEnum | None
    info: str | None
    avatar: str | None
    user_id: int

    model_config = {"from_attributes": True}
