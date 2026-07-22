from decimal import Decimal

from models import CertificationModel
from src.models import MovieModel, StarModel, DirectorModel, GenreModel


def create_movie(certification_id, **kwargs) -> MovieModel:
    default_data = {
        "name": "Test movie",
        "year": 2024,
        "time": 120,
        "imdb": 8.0,
        "votes": 1000,
        "meta_score": 80,
        "gross": 1000000,
        "description": "Test movie description",
        "price": Decimal("10.00"),
        "certification_id": certification_id,
    }
    default_data.update(kwargs)
    return MovieModel(**default_data)


def create_certification(**kwargs) -> CertificationModel:
    default_data = {
        "name": "Test_certification",
    }
    default_data.update(kwargs)
    return CertificationModel(**default_data)


def create_star(**kwargs) -> StarModel:
    default_data = {
        "name": "Test_star",
    }
    default_data.update(kwargs)
    return StarModel(**default_data)


def create_director(**kwargs) -> DirectorModel:
    default_data = {
        "name": "Test_director",
    }
    default_data.update(kwargs)
    return DirectorModel(**default_data)


def create_genre(**kwargs) -> GenreModel:
    default_data = {
        "name": "Test_genre",
    }
    default_data.update(kwargs)
    return GenreModel(**default_data)
