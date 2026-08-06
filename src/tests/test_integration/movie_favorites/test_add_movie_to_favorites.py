from datetime import timedelta

import pytest
from sqlalchemy import select

from src.models import (
    UserGroupModel,
    UserGroupEnum,
    UserModel,
    MovieModel,
    FavoriteMovieModel
)


@pytest.mark.asyncio
async def test_add_movie_to_favorite_returns_401_when_not_authenticated(client):
    """
    Verify that access is denied when the user is not authenticated.
    """

    response = await client.post("/api/v1/cinema/movies/1/favorite/")

    assert (
        response.status_code == 401
    ), "Expected status code 401 for an unauthenticated user."

    assert (
        response.json()["detail"] == "Not authenticated"
    ), "Unexpected error message for an unauthenticated user."


@pytest.mark.asyncio
async def test_add_movie_to_favorite_returns_401_for_invalid_access_token(client):
    """
    Verify that users with an invalid access token cannot access the endpoint.
    """
    response = await client.post(
        "/api/v1/cinema/movies/1/favorite/",
        headers={"Authorization": f"Bearer invalid_access_token"},
    )

    assert (
        response.status_code == 401
    ), "Expected status code 401 for an invalid access token."

    assert (
        response.json()["detail"] == "Invalid token."
    ), "Unexpected error message for an invalid token."


@pytest.mark.asyncio
async def test_add_movie_to_favorite_returns_401_when_authenticated_user_does_not_exist(
    client, jwt_manager
):
    """
    Verify that access is denied when the user does not exist.
    """
    access_token = jwt_manager.create_access_token({"user_id": 17})

    response = await client.post(
        "/api/v1/cinema/movies/1/favorite/",
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert (
        response.status_code == 401
    ), "Expected status code 401 when the user does not exist."

    assert (
        response.json()["detail"] == "User does not exist."
    ), "Unexpected error message for a nonexistent user."


@pytest.mark.asyncio
async def test_add_movie_to_favorite_returns_401_for_expired_access_token(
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
        "/api/v1/cinema/movies/1/favorite/",
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert (
        response.status_code == 401
    ), "Expected status code 401 for token has expired."

    assert (
        response.json()["detail"] == "Token has expired."
    ), "Unexpected error message for token has expired."


@pytest.mark.asyncio
async def test_add_movie_to_favorite_returns_200_for_authenticated_user_success(
    client, db_session, jwt_manager, seed_user_groups, seed_database
):
    """
    Verify that an authenticated user can add a movie to favorite.
    """
    stmt = select(UserGroupModel).where(UserGroupModel.name == UserGroupEnum.USER)
    result = await db_session.execute(stmt)
    user_group = result.scalar_one_or_none()
    assert user_group is not None, "Default user group should exist."

    stmt_movie = select(MovieModel).limit(1)
    result = await db_session.execute(stmt_movie)
    movie_record = result.scalar_one_or_none()
    assert movie_record is not None, "Movie should exist in the database."

    user = UserModel.create(
        email="currentuser@example.com",
        raw_password="StrongPassword123!",
        group_id=user_group.id,
    )
    user.is_active = True

    db_session.add(user)
    await db_session.commit()

    access_token = jwt_manager.create_access_token({"user_id": user.id})
    movie_id = movie_record.id
    user_id = user.id
    url = f"/api/v1/cinema/movies/{movie_id}/favorite/"
    response = await client.post(
        url=url,
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert response.status_code == 200, "User should receive 200."
    response_data = response.json()

    assert response_data["id"] is not None, "Id should not be none."
    assert response_data["user_id"] == user_id, "User ID mismatch with value in the response."
    assert response_data["movie_id"] == movie_id, "Movie ID mismatch with value in the response."

    stmt = select(FavoriteMovieModel).where(
        FavoriteMovieModel.id == response_data["id"],
    )
    result = await db_session.execute(stmt)
    favorite = result.scalar_one_or_none()

    assert favorite is not None, "Favorite should exist in the database."
    assert favorite.user_id == user_id, "User ID mismatch with value in the database."
    assert favorite.movie_id == movie_id, "Movie ID mismatch with value in the database."


@pytest.mark.asyncio
async def test_add_movie_to_favorite_returns_404_received_movie_id_not_found(
    client, db_session, jwt_manager, seed_user_groups
):
    """
    Verify if a movie with the received ID not found, an HTTP 404 error is returned.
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
    not_existing_movie_id = 17
    url = f"/api/v1/cinema/movies/{not_existing_movie_id}/favorite/"
    response = await client.post(
        url=url,
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert response.status_code == 404, "User should receive 404"
    assert response.json()["detail"] == "Movie with the given ID was not found."


@pytest.mark.asyncio
async def test_add_movie_to_favorite_returns_409_duplicate_error(
    client, db_session, jwt_manager, seed_user_groups, seed_database
):
    """
    Verify that a user receives a 409 error when user try to add a duplicate movie.
    """
    stmt = select(UserGroupModel).where(UserGroupModel.name == UserGroupEnum.USER)
    result = await db_session.execute(stmt)
    user_group = result.scalar_one_or_none()
    assert user_group is not None, "Default user group should exist."

    stmt_movie = select(MovieModel).limit(1)
    result = await db_session.execute(stmt_movie)
    movie_record = result.scalar_one_or_none()
    assert movie_record is not None, "Movie should exist in the database."

    user = UserModel.create(
        email="currentuser@example.com",
        raw_password="StrongPassword123!",
        group_id=user_group.id,
    )
    user.is_active = True

    db_session.add(user)
    await db_session.commit()

    favorite_movie = FavoriteMovieModel(user_id=user.id, movie_id=movie_record.id)

    db_session.add(favorite_movie)
    await db_session.commit()

    access_token = jwt_manager.create_access_token({"user_id": user.id})
    movie_id = movie_record.id
    url = f"/api/v1/cinema/movies/{movie_id}/favorite/"
    response = await client.post(
        url=url,
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert response.status_code == 409, "User should receive 409"
    assert response.json()["detail"] == "Movie with the given ID was already favorite."
