from pydantic import BaseModel


class GenreBaseSchema(BaseModel):
    name: str

    model_config = {
        "from_attributes": True,
    }


class DirectorBaseSchema(BaseModel):
    name: str

    model_config = {
        "from_attributes": True,
    }


class StarBaseSchema(BaseModel):
    name: str

    model_config = {
        "from_attributes": True,
    }
