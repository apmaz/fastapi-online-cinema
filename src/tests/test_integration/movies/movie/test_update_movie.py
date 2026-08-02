from datetime import timedelta
from sqlalchemy.exc import IntegrityError
from unittest.mock import patch

import pytest
from sqlalchemy import select

from src.models import UserGroupModel, UserGroupEnum, UserModel, MovieModel


@pytest.mark.asyncio
async def test_update_movie_returns_401_when_not_authenticated(client):
    """
    Verify that access is denied when the user is not authenticated.
    """
    response = await client.patch("/api/v1/cinema/movies/10/")

    assert (
        response.status_code == 401
    ), "Expected status code 401 for an unauthenticated user."

    assert (
        response.json()["detail"] == "Not authenticated"
    ), "Unexpected error message for an unauthenticated user."


@pytest.mark.asyncio
async def test_update_movie_returns_401_for_invalid_access_token(client):
    """
    Verify that users with an invalid access token cannot access the endpoint.
    """
    response = await client.patch(
        "/api/v1/cinema/movies/10/",
        headers={"Authorization": f"Bearer invalid_access_token"},
    )

    assert (
        response.status_code == 401
    ), "Expected status code 401 for an invalid access token."

    assert (
        response.json()["detail"] == "Invalid token."
    ), "Unexpected error message for an invalid token."


@pytest.mark.asyncio
async def test_update_movie_returns_401_when_authenticated_user_does_not_exist(
    client, jwt_manager
):
    """
    Verify that access is denied when the user does not exist.
    """
    access_token = jwt_manager.create_access_token({"user_id": 17})

    response = await client.patch(
        "/api/v1/cinema/movies/10/",
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert (
        response.status_code == 401
    ), "Expected status code 401 when the user does not exist."

    assert (
        response.json()["detail"] == "User does not exist."
    ), "Unexpected error message for a nonexistent user."


@pytest.mark.asyncio
async def test_update_movie_returns_401_for_expired_access_token(
    client,
    jwt_manager,
):
    """
    Verify that users with an expired access token cannot access the endpoint.
    """
    access_token = jwt_manager.create_access_token(
        {"user_id": 17}, expires_delta=timedelta(days=-1)
    )
    response = await client.patch(
        "/api/v1/cinema/movies/10/",
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert (
        response.status_code == 401
    ), "Expected status code 401 for token has expired."

    assert (
        response.json()["detail"] == "Token has expired."
    ), "Unexpected error message for token has expired."


@pytest.mark.asyncio
async def test_update_movie_returns_403_for_authenticated_user(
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
    response = await client.patch(
        "/api/v1/cinema/movies/10/",
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert (
        response.status_code == 403
    ), "Authenticated user should receive 403 Forbidden."


@pytest.mark.asyncio
async def test_update_movie_returns_200_for_admin_user(
    client, db_session, jwt_manager, seed_user_groups, seed_database
):
    """
    Verify that an admin user can update a movie.
    """
    stmt = select(UserGroupModel).where(UserGroupModel.name == UserGroupEnum.ADMIN)
    result = await db_session.execute(stmt)
    admin_group = result.scalar_one_or_none()
    assert admin_group is not None, "Default admin group should exist."

    stmt = select(MovieModel).limit(1)
    result = await db_session.execute(stmt)
    movie_record = result.scalar_one_or_none()
    assert movie_record is not None, "Movie should exist in the database."

    admin = UserModel.create(
        email="testadmin@example.com",
        raw_password="StrongPassword123!",
        group_id=admin_group.id,
    )
    admin.is_active = True

    db_session.add(admin)
    await db_session.commit()

    movie_record_id = movie_record.id
    movie_data = {
        "name": "Updated movie",
        "year": 2006,
        "time": 121,
        "imdb": 2,
        "votes": 2,
        "meta_score": 2,
        "gross": 1,
        "description": "Updated movie description",
        "price": 18,
    }

    access_token = jwt_manager.create_access_token({"user_id": admin.id})
    url = f"/api/v1/cinema/movies/{movie_record_id}/"
    response = await client.patch(
        url=url,
        headers={"Authorization": f"Bearer {access_token}"},
        json=movie_data,
    )

    assert response.status_code == 200, "User should receive 200"
    response_data = response.json()
    assert response_data["detail"] == "Movie updated successfully."

    db_session.expire_all()

    stmt_movie = select(MovieModel).where(MovieModel.id == movie_record_id)
    result = await db_session.execute(stmt_movie)
    updated_movie_record = result.scalar_one_or_none()
    assert updated_movie_record is not None, "Movie should exist in the database."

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
        assert movie_data[field] == getattr(
            updated_movie_record, field
        ), f"Movie {field} should match."
    assert movie_data["price"] == getattr(
        updated_movie_record, "price"
    ), f"Movie price should match."


@pytest.mark.asyncio
async def test_update_movie_returns_200_for_moderator_user(
    client, db_session, jwt_manager, seed_user_groups, seed_database
):
    """
    Verify that an moderator user can update a movie.
    """
    stmt = select(UserGroupModel).where(UserGroupModel.name == UserGroupEnum.MODERATOR)
    result = await db_session.execute(stmt)
    moderator_group = result.scalar_one_or_none()
    assert moderator_group is not None, "Default moderator group should exist."

    stmt = select(MovieModel).limit(1)
    result = await db_session.execute(stmt)
    movie_record = result.scalar_one_or_none()
    assert movie_record is not None, "Movie should exist in the database."

    moderator = UserModel.create(
        email="testadmin@example.com",
        raw_password="StrongPassword123!",
        group_id=moderator_group.id,
    )
    moderator.is_active = True

    db_session.add(moderator)
    await db_session.commit()

    movie_record_id = movie_record.id

    movie_data = {
        "name": "Updated movie",
        "year": 2006,
        "time": 121,
        "imdb": 2,
        "votes": 2,
        "meta_score": 2,
        "gross": 1,
        "description": "Updated movie description",
        "price": 18,
    }

    access_token = jwt_manager.create_access_token({"user_id": moderator.id})
    url = f"/api/v1/cinema/movies/{movie_record_id}/"
    response = await client.patch(
        url=url,
        headers={"Authorization": f"Bearer {access_token}"},
        json=movie_data,
    )

    assert response.status_code == 200, "User should receive 200"
    response_data = response.json()
    assert response_data["detail"] == "Movie updated successfully."

    db_session.expire_all()

    stmt_movie = select(MovieModel).where(MovieModel.id == movie_record_id)
    result = await db_session.execute(stmt_movie)
    updated_movie_record = result.scalar_one_or_none()
    assert updated_movie_record is not None, "Movie should exist in the database."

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
        assert movie_data[field] == getattr(
            updated_movie_record, field
        ), f"Movie {field} should match."
    assert movie_data["price"] == getattr(
        updated_movie_record, "price"
    ), f"Movie price should match."


@pytest.mark.asyncio
async def test_update_movie_returns_404_received_id_not_found(
    client, db_session, jwt_manager, seed_user_groups
):
    """
    Verify if a movie with the received ID not found, an HTTP 404 error is returned.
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
        "name": "Updated movie",
        "year": 2006,
        "time": 121,
        "imdb": 2,
        "votes": 2,
        "meta_score": 2,
        "gross": 1,
        "description": "Updated movie description",
        "price": 18,
    }

    not_existing_movie_id = 17
    access_token = jwt_manager.create_access_token({"user_id": admin.id})
    url = f"/api/v1/cinema/movies/{not_existing_movie_id}/"
    response = await client.patch(
        url=url,
        headers={"Authorization": f"Bearer {access_token}"},
        json=movie_data,
    )

    assert response.status_code == 404, "User should receive 404"
    assert response.json()["detail"] == "Movie with the given ID was not found."


@pytest.mark.asyncio
async def test_update_movie_returns_400_integrity_error(
    client, db_session, jwt_manager, seed_user_groups, seed_database
):
    """
    Validates that the endpoint returns a 400 status code and an appropriate error message.
    """
    stmt = select(UserGroupModel).where(UserGroupModel.name == UserGroupEnum.ADMIN)
    result = await db_session.execute(stmt)
    admin_group = result.scalar_one_or_none()
    assert admin_group is not None, "Default admin group should exist."

    stmt = select(MovieModel).limit(1)
    result = await db_session.execute(stmt)
    movie_record = result.scalar_one_or_none()
    assert movie_record is not None, "Movie should exist in the database."

    admin = UserModel.create(
        email="testadmin@example.com",
        raw_password="StrongPassword123!",
        group_id=admin_group.id,
    )
    admin.is_active = True

    db_session.add(admin)
    await db_session.commit()

    movie_record_id = movie_record.id
    movie_data = {
        "name": "Updated movie",
        "year": 2006,
        "time": 121,
        "imdb": 2,
        "votes": 2,
        "meta_score": 2,
        "gross": 1,
        "description": "Updated movie description",
        "price": 18,
    }

    access_token = jwt_manager.create_access_token({"user_id": admin.id})
    url = f"/api/v1/cinema/movies/{movie_record_id}/"

    with patch(
        "routes.movies.AsyncSession.commit",
        side_effect=IntegrityError("", {}, Exception("Invalid input data.")),
    ):
        response = await client.patch(
            url=url,
            json=movie_data,
            headers={"Authorization": f"Bearer {access_token}"},
        )
    assert response.status_code == 400, "Expected status code 400"
    assert (
        response.json()["detail"] == "Invalid input data."
    ), "Unexpected error message for IntegrityError."
