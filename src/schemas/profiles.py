from datetime import date

from pydantic import BaseModel

from src.models import GenderEnum


class UserProfileResponseSchema(BaseModel):
    first_name: str | None
    last_name: str | None
    date_of_birth: date | None
    gender: GenderEnum | None
    info: str | None
    avatar: str | None

    model_config = {"from_attributes": True}
