import random
from decimal import Decimal
from faker import Faker
from sqlalchemy.ext.asyncio import AsyncSession

from src.models import MovieModel, StarModel, DirectorModel, GenreModel, CertificationModel

fake = Faker()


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


async def create_movies_for_test_in_db(
    db_session: AsyncSession, count=10
) -> AsyncSession:

    GENRES = [
        "Action",
        "Adventure",
        "Animation",
        "Biography",
        "Comedy",
        "Crime",
        "Drama",
        "Family",
        "Fantasy",
        "History",
        "Horror",
        "Music",
        "Mystery",
        "Romance",
        "Sci-Fi",
        "Thriller",
        "Western",
    ]
    genres = [create_genre(name=genre) for genre in GENRES]
    db_session.add_all(genres)

    for num in range(count):
        certificate = create_certification(
            name=f"CERT_{num + 1}{random.randint(100, 200)}"
        )
        db_session.add(certificate)
        await db_session.flush()

        movie = create_movie(
            certificate.id,
            name=" ".join(fake.words(nb=3)).capitalize(),
            year=random.randint(2000, 2025),
            time=random.randint(100, 140),
            imdb=random.randint(1, 10),
            votes=random.randint(1, 100),
            meta_score=random.randint(1, 100),
            gross=0,
            description=fake.sentence(nb_words=10).capitalize(),
            price=random.randint(10, 25),
        )

        movie.genres = random.sample(genres, k=2)
        movie.directors = [
            create_director(name=fake.unique.name()),
            create_director(name=fake.unique.name()),
        ]
        movie.stars = [
            create_star(name=fake.unique.name()),
            create_star(name=fake.unique.name()),
        ]

        db_session.add(movie)

    await db_session.commit()
    return db_session
