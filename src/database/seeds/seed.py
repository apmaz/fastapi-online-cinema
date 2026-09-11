import random
from decimal import Decimal

from sqlalchemy import select, func
from sqlalchemy.ext.asyncio.session import AsyncSession

from src.models import (
    GenreModel,
    CertificationModel,
    DirectorModel,
    StarModel,
    MovieModel,
    UserGroupModel,
    UserGroupEnum,
    UserModel
)
from faker import Faker


fake = Faker()


async def seed_user_groups(db_session: AsyncSession) -> None:
    count_group_stmt = select(func.count(UserGroupModel.id))
    result = await db_session.execute(count_group_stmt)
    existing_groups = result.scalar()

    if existing_groups == 0:
        print("Starting seeding user groups to the database...")
        groups = [UserGroupModel(name=group) for group in UserGroupEnum]
        db_session.add_all(groups)
        await db_session.commit()
        print("User groups seeded successfully to the database.")
    else:
        print("User groups already exists in the database.")


async def seed_users(db_session: AsyncSession) -> None:
    count_user_stmt = select(func.count(UserModel.id))
    result = await db_session.execute(count_user_stmt)
    existing_users = result.scalar()

    if existing_users == 0:
        print("Starting seeding users to the database...")
        stmt = select(UserGroupModel)
        result = await db_session.execute(stmt)
        user_groups = result.scalars()

        for group in user_groups:
            new_user = UserModel.create(
                email=f"test_{group.name.value}_user@example.com",
                raw_password="StrongPassword123!",
                group_id=group.id,
            )
            new_user.is_active = True
            db_session.add(new_user)
        await db_session.commit()

        print("Users seeded successfully to the database.")
    else:
        print("Users already exists in the database.")


async def seed_movies(db_session: AsyncSession) -> None:
    count_movies_stmt = select(func.count(MovieModel.id))
    result = await db_session.execute(count_movies_stmt)
    existing_movies = result.scalar()

    if existing_movies == 0:
        print("Starting seeding movies to the database...")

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

        MOVIE_NAMES = [
            "The Shawshank Redemption",
            "The Godfather",
            "The Dark Knight",
            "Pulp Fiction",
            "Forrest Gump",
            "Inception",
            "The Matrix",
            "Interstellar",
            "Fight Club",
            "The Lord of the Rings",
            "Gladiator",
            "Titanic",
            "Avatar",
            "The Green Mile",
            "The Silence of the Lambs",
            "Back to the Future",
            "Jurassic Park",
            "The Wolf of Wall Street",
            "Pirates of the Caribbean",
            "The Departed",
        ]

        genres = [GenreModel(name=genre) for genre in GENRES]
        db_session.add_all(genres)

        for index, name in enumerate(MOVIE_NAMES):
            certificate = CertificationModel(
                name=f"CERT_{index + 1}{random.randint(100, 200)}"
            )
            db_session.add(certificate)
            await db_session.flush()

            movie = MovieModel(
                certification_id=certificate.id,
                name=name,
                year=random.randint(2000, 2025),
                time=random.randint(100, 140),
                imdb=random.randint(1, 10),
                votes=random.randint(1, 100),
                meta_score=random.randint(1, 100),
                gross=0,
                description=fake.sentence(nb_words=10).capitalize(),
                price=Decimal(random.randint(10, 25)),
            )

            movie.genres = random.sample(genres, k=2)
            movie.directors = [
                DirectorModel(name=fake.unique.name()),
                DirectorModel(name=fake.unique.name()),
            ]
            movie.stars = [
                StarModel(name=fake.unique.name()),
                StarModel(name=fake.unique.name()),
            ]

            db_session.add(movie)

        await db_session.commit()
        print("Movies seeded successfully to the database.")
    else:
        print("Movies already exists in the database.")
