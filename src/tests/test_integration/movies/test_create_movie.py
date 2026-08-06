from datetime import timedelta
from decimal import Decimal
from unittest.mock import patch

import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from src.models import (
    UserGroupModel,
    UserGroupEnum,
    UserModel,
    CertificationModel,
    GenreModel,
    StarModel,
    DirectorModel,
    MovieModel,
)


@pytest.mark.asyncio
async def test_create_movie_returns_401_when_not_authenticated(client):
    """
    Verify that access is denied when the user is not authenticated.
    """

    response = await client.post("/api/v1/cinema/movies/")

    assert (
        response.status_code == 401
    ), "Expected status code 401 for an unauthenticated user."

    assert (
        response.json()["detail"] == "Not authenticated"
    ), "Unexpected error message for an unauthenticated user."


@pytest.mark.asyncio
async def test_create_movie_returns_401_for_invalid_access_token(client):
    """
    Verify that users with an invalid access token cannot access the endpoint.
    """
    response = await client.post(
        "/api/v1/cinema/movies/",
        headers={"Authorization": f"Bearer invalid_access_token"},
    )

    assert (
        response.status_code == 401
    ), "Expected status code 401 for an invalid access token."

    assert (
        response.json()["detail"] == "Invalid token."
    ), "Unexpected error message for an invalid token."


@pytest.mark.asyncio
async def test_create_movie_returns_401_when_authenticated_user_does_not_exist(
    client, jwt_manager
):
    """
    Verify that access is denied when the user does not exist.
    """
    access_token = jwt_manager.create_access_token({"user_id": 17})

    response = await client.post(
        "/api/v1/cinema/movies/",
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert (
        response.status_code == 401
    ), "Expected status code 401 when the user does not exist."

    assert (
        response.json()["detail"] == "User does not exist."
    ), "Unexpected error message for a nonexistent user."


@pytest.mark.asyncio
async def test_create_movie_returns_401_for_expired_access_token(
    client,
    jwt_manager,
):
    """
    Verify that users with an expired access token cannot access the endpoint.
    """
    access_token = jwt_manager.create_access_token(
        {"user_id": 17}, expires_delta=timedelta(days=-1)
    )
    response = await client.post(
        "/api/v1/cinema/movies/",
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert (
        response.status_code == 401
    ), "Expected status code 401 for token has expired."

    assert (
        response.json()["detail"] == "Token has expired."
    ), "Unexpected error message for token has expired."


@pytest.mark.asyncio
async def test_create_movie_returns_403_for_authenticated_user(
    client, db_session, jwt_manager, seed_user_groups
):
    """
    Verify that authenticated user cannot access the endpoint.
    """
    stmt = select(UserGroupModel).where(UserGroupModel.name == UserGroupEnum.USER)
    result = await db_session.execute(stmt)
    user_group = result.scalar_one_or_none()
    assert user_group is not None, "Default user group should exist."

    user = UserModel.create(
        email="testuser@example.com",
        raw_password="StrongPassword123!",
        group_id=user_group.id,
    )
    user.is_active = True
    db_session.add(user)
    await db_session.commit()

    access_token = jwt_manager.create_access_token({"user_id": user.id})
    response = await client.post(
        "/api/v1/cinema/movies/",
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert (
        response.status_code == 403
    ), "Authenticated user should receive 403 Forbidden."


@pytest.mark.asyncio
async def test_create_movie_returns_201_for_admin_user(
    client, db_session, jwt_manager, seed_user_groups
):
    """
    Verify that an admin user can create a movie.
    """
    stmt = select(UserGroupModel).where(UserGroupModel.name == UserGroupEnum.ADMIN)
    result = await db_session.execute(stmt)
    admin_group = result.scalar_one_or_none()
    assert admin_group is not None, "Default admin group should exist."

    admin = UserModel.create(
        email="testadmin@example.com",
        raw_password="StrongPassword123!",
        group_id=admin_group.id,
    )
    admin.is_active = True
    db_session.add(admin)
    await db_session.commit()

    movie_data = {
        "name": "Test movie",
        "year": 2005,
        "time": 120,
        "imdb": 1,
        "votes": 1,
        "meta_score": 1,
        "gross": 0,
        "description": "Test movie description",
        "price": 17,
        "certification": "1",
        "genres": ["Action", "Comedy"],
        "stars": ["Bread Pit", "Mikal Json"],
        "directors": ["Robert Pit", "Jonn Dow"],
    }

    access_token = jwt_manager.create_access_token({"user_id": admin.id})
    url = "/api/v1/cinema/movies/"
    response = await client.post(
        url=url,
        headers={"Authorization": f"Bearer {access_token}"},
        json=movie_data,
    )

    assert response.status_code == 201, "User should receive 201."
    response_data = response.json()

    fields = [
        "name",
        "year",
        "time",
        "imdb",
        "votes",
        "meta_score",
        "gross",
        "description",
    ]

    for field in fields:
        assert movie_data[field] == response_data[field], f"Movie {field} should match."
    assert movie_data["price"] == Decimal(
        response_data["price"]
    ), "Movie price should match."

    stmt_cert = select(CertificationModel).where(
        CertificationModel.name == movie_data["certification"]
    )
    result = await db_session.execute(stmt_cert)
    movie_cert = result.scalar_one_or_none()
    assert movie_cert is not None, "Certification should exist in the database."
    assert (
        movie_data["certification"] == movie_cert.name
    ), "Certification name should match."

    for genre in movie_data["genres"]:
        stmt_genre = select(GenreModel).where(GenreModel.name == genre)
        result = await db_session.execute(stmt_genre)
        genre_record = result.scalar_one_or_none()
        assert genre_record is not None, "Genre should exist in the database."

    for star in movie_data["stars"]:
        stmt_star = select(StarModel).where(StarModel.name == star)
        result = await db_session.execute(stmt_star)
        star_record = result.scalar_one_or_none()
        assert star_record is not None, "Star should exist in the database."

    for director in movie_data["directors"]:
        stmt_director = select(DirectorModel).where(DirectorModel.name == director)
        result = await db_session.execute(stmt_director)
        director_record = result.scalar_one_or_none()
        assert director_record is not None, "Director should exist in the database."

    stmt_movie = select(MovieModel).where(MovieModel.id == response_data["id"])
    result = await db_session.execute(stmt_movie)
    movie_record = result.scalar_one_or_none()
    assert movie_record is not None, "Movie should exist in the database."


@pytest.mark.asyncio
async def test_create_movie_returns_201_for_moderator_user(
    client, db_session, jwt_manager, seed_user_groups
):
    """
    Verify that a moderator user can create a movie.
    """
    stmt = select(UserGroupModel).where(UserGroupModel.name == UserGroupEnum.MODERATOR)
    result = await db_session.execute(stmt)
    moderator_group = result.scalar_one_or_none()
    assert moderator_group is not None, "Default moderator group should exist."

    moderator = UserModel.create(
        email="testmoderator@example.com",
        raw_password="StrongPassword123!",
        group_id=moderator_group.id,
    )
    moderator.is_active = True
    db_session.add(moderator)
    await db_session.commit()

    movie_data = {
        "name": "Test movie",
        "year": 2005,
        "time": 120,
        "imdb": 1,
        "votes": 1,
        "meta_score": 1,
        "gross": 0,
        "description": "Test movie description",
        "price": 17,
        "certification": "1",
        "genres": ["Action", "Comedy"],
        "stars": ["Bread Pit", "Mikal Json"],
        "directors": ["Robert Pit", "Jonn Dow"],
    }

    access_token = jwt_manager.create_access_token({"user_id": moderator.id})
    url = "/api/v1/cinema/movies/"
    response = await client.post(
        url=url,
        headers={"Authorization": f"Bearer {access_token}"},
        json=movie_data,
    )

    assert response.status_code == 201, "User should receive 201."
    response_data = response.json()

    fields = [
        "name",
        "year",
        "time",
        "imdb",
        "votes",
        "meta_score",
        "gross",
        "description",
    ]

    for field in fields:
        assert movie_data[field] == response_data[field], f"Movie {field} should match."
    assert movie_data["price"] == Decimal(
        response_data["price"]
    ), "Movie price should match."

    stmt_cert = select(CertificationModel).where(
        CertificationModel.name == movie_data["certification"]
    )
    result = await db_session.execute(stmt_cert)
    movie_cert = result.scalar_one_or_none()
    assert movie_cert is not None, "Certification should exist in the database."
    assert (
        movie_data["certification"] == movie_cert.name
    ), "Certification name should match."

    for genre in movie_data["genres"]:
        stmt_genre = select(GenreModel).where(GenreModel.name == genre)
        result = await db_session.execute(stmt_genre)
        genre_record = result.scalar_one_or_none()
        assert genre_record is not None, "Genre should exist in the database."

    for star in movie_data["stars"]:
        stmt_star = select(StarModel).where(StarModel.name == star)
        result = await db_session.execute(stmt_star)
        star_record = result.scalar_one_or_none()
        assert star_record is not None, "Star should exist in the database."

    for director in movie_data["directors"]:
        stmt_director = select(DirectorModel).where(DirectorModel.name == director)
        result = await db_session.execute(stmt_director)
        director_record = result.scalar_one_or_none()
        assert director_record is not None, "Director should exist in the database."

    stmt_movie = select(MovieModel).where(MovieModel.id == response_data["id"])
    result = await db_session.execute(stmt_movie)
    movie_record = result.scalar_one_or_none()
    assert movie_record is not None, "Movie should exist in the database."


@pytest.mark.asyncio
async def test_create_movie_returns_409_duplicate_error(
    client, db_session, jwt_manager, seed_user_groups, seed_database
):
    """
    Verify that a user receives a 409 error when creating a duplicate movie.
    """
    stmt = select(UserGroupModel).where(UserGroupModel.name == UserGroupEnum.ADMIN)
    result = await db_session.execute(stmt)
    admin_group = result.scalar_one_or_none()
    assert admin_group is not None, "Default admin group should exist."

    stmt = select(MovieModel).limit(1)
    result = await db_session.execute(stmt)
    existing_movie = result.scalar_one_or_none()
    assert existing_movie is not None, "Movie should exist in the database."

    admin = UserModel.create(
        email="testadmin@example.com",
        raw_password="StrongPassword123!",
        group_id=admin_group.id,
    )
    admin.is_active = True

    movie_data = {
        "name": existing_movie.name,
        "year": existing_movie.year,
        "time": 120,
        "imdb": 1,
        "votes": 1,
        "meta_score": 1,
        "gross": 0,
        "description": "Test movie description",
        "price": 17,
        "certification": "1",
        "genres": ["Action", "Comedy"],
        "stars": ["Bread Pit", "Mikal Json"],
        "directors": ["Robert Pit", "Jonn Dow"],
    }

    db_session.add(admin)
    await db_session.commit()

    access_token = jwt_manager.create_access_token({"user_id": admin.id})
    url = "/api/v1/cinema/movies/"
    response = await client.post(
        url=url,
        headers={"Authorization": f"Bearer {access_token}"},
        json=movie_data,
    )

    assert response.status_code == 409, "User should receive 409."
    assert (
        response.json()["detail"]
        == f"A movie with the name '{movie_data["name"]}' and release year '{movie_data["year"]}' already exists."
    )


@pytest.mark.asyncio
async def test_create_movie_returns_400_integrity_error(
    client, db_session, jwt_manager, seed_user_groups
):
    """
    Validates that the endpoint returns a 400 status code and an appropriate error message.
    """
    stmt = select(UserGroupModel).where(UserGroupModel.name == UserGroupEnum.ADMIN)
    result = await db_session.execute(stmt)
    admin_group = result.scalar_one_or_none()
    assert admin_group is not None, "Default admin group should exist."

    admin = UserModel.create(
        email="testadmin@example.com",
        raw_password="StrongPassword123!",
        group_id=admin_group.id,
    )
    admin.is_active = True
    db_session.add(admin)
    await db_session.commit()

    movie_data = {
        "name": "Test movie",
        "year": 2005,
        "time": 120,
        "imdb": 1,
        "votes": 1,
        "meta_score": 1,
        "gross": 0,
        "description": "Test movie description",
        "price": 17,
        "certification": "1",
        "genres": ["Action", "Comedy"],
        "stars": ["Bread Pit", "Mikal Json"],
        "directors": ["Robert Pit", "Jonn Dow"],
    }

    access_token = jwt_manager.create_access_token({"user_id": admin.id})
    url = "/api/v1/cinema/movies/"

    with patch(
        "routes.movies.AsyncSession.commit",
        side_effect=IntegrityError("", {}, Exception("Invalid input data.")),
    ):
        response = await client.post(
            url=url,
            json=movie_data,
            headers={"Authorization": f"Bearer {access_token}"},
        )
    assert response.status_code == 400, "Expected status code 400"
    assert (
        response.json()["detail"] == "Invalid input data."
    ), "Unexpected error message for IntegrityError."
