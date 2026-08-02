from datetime import timedelta

import pytest
from sqlalchemy import select

from src.models import UserGroupModel, UserGroupEnum, MovieModel, UserModel, RatingMovieModel


@pytest.mark.asyncio
async def test_delete_movie_rating_returns_401_when_not_authenticated(client):
    """
    Verify that access is denied when the user is not authenticated.
    """

    response = await client.delete("/api/v1/cinema/movies/10/rating/")

    assert (
        response.status_code == 401
    ), "Expected status code 401 for an unauthenticated user."

    assert (
        response.json()["detail"] == "Not authenticated"
    ), "Unexpected error message for an unauthenticated user."


@pytest.mark.asyncio
async def test_delete_movie_rating_returns_401_for_invalid_access_token(client):
    """
    Verify that users with an invalid access token cannot access the endpoint.
    """
    response = await client.delete(
        "/api/v1/cinema/movies/10/rating/",
        headers={"Authorization": f"Bearer invalid_access_token"},
    )

    assert (
        response.status_code == 401
    ), "Expected status code 401 for an invalid access token."

    assert (
        response.json()["detail"] == "Invalid token."
    ), "Unexpected error message for an invalid token."


@pytest.mark.asyncio
async def test_delete_movie_rating_returns_401_when_authenticated_user_does_not_exist(
    client, jwt_manager
):
    """
    Verify that access is denied when the user does not exist.
    """
    access_token = jwt_manager.create_access_token({"user_id": 17})

    response = await client.delete(
        "/api/v1/cinema/movies/10/rating/",
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert (
        response.status_code == 401
    ), "Expected status code 401 when the user does not exist."

    assert (
        response.json()["detail"] == "User does not exist."
    ), "Unexpected error message for a nonexistent user."


@pytest.mark.asyncio
async def test_delete_movie_rating_returns_401_for_expired_access_token(
    client,
    jwt_manager,
):
    """
    Verify that users with an expired access token cannot access the endpoint.
    """
    access_token = jwt_manager.create_access_token(
        {"user_id": 17}, expires_delta=timedelta(days=-1)
    )
    response = await client.delete(
        "/api/v1/cinema/movies/10/rating/",
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert (
        response.status_code == 401
    ), "Expected status code 401 for token has expired."

    assert (
        response.json()["detail"] == "Token has expired."
    ), "Unexpected error message for token has expired."


@pytest.mark.asyncio
async def test_delete_movie_rating_returns_404_received_movie_id_not_found(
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
        email="test_current_user@example.com",
        raw_password="StrongPassword123!",
        group_id=user_group.id,
    )
    user.is_active = True

    db_session.add(user)
    await db_session.commit()

    access_token = jwt_manager.create_access_token({"user_id": user.id})
    not_existing_movie_id = 1

    response = await client.delete(
        f"/api/v1/cinema/movies/{not_existing_movie_id}/rating/",
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert (
        response.status_code == 404
    ), "Authenticated user should receive 404 Not found."
    assert response.json()["detail"] == "Movie was not found."


@pytest.mark.asyncio
async def test_delete_movie_rating_returns_404_rating_not_found(
    client, db_session, jwt_manager, seed_user_groups, seed_database
):
    """
    Verify that the endpoint returns an HTTP 404 error if the current user's rating for the specified movie does not exist.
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
        email="test_current_user@example.com",
        raw_password="StrongPassword123!",
        group_id=user_group.id,
    )
    user.is_active = True

    db_session.add(user)
    await db_session.commit()

    access_token = jwt_manager.create_access_token({"user_id": user.id})
    response = await client.delete(
        f"/api/v1/cinema/movies/{movie_record.id}/rating/",
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert (
        response.status_code == 404
    ), "Authenticated user should receive 404 Not found."
    assert response.json()["detail"] == "Rating was not found."


@pytest.mark.asyncio
async def test_delete_movie_rating_returns_204_success(
    client, db_session, jwt_manager, seed_user_groups, seed_database
):
    """
    Verify that an authenticated user can delete own rating for movie.
    """
    stmt = select(UserGroupModel).where(UserGroupModel.name == UserGroupEnum.USER)
    result = await db_session.execute(stmt)
    user_group = result.scalar_one_or_none()
    assert user_group is not None, "Default user group should exist."

    stmt = select(MovieModel)
    result = await db_session.execute(stmt)
    movie_record = result.scalars().first()
    assert movie_record is not None, "Movie should exist in the database."

    user = UserModel.create(
        email="test_current_user@example.com",
        raw_password="StrongPassword123!",
        group_id=user_group.id,
    )
    user.is_active = True

    db_session.add(user)
    await db_session.commit()

    rating = RatingMovieModel(
        user_id=user.id,
        movie_id=movie_record.id,
        rating=7,
    )
    db_session.add(rating)
    await db_session.commit()

    access_token = jwt_manager.create_access_token({"user_id": user.id})
    movie_id = movie_record.id

    response = await client.delete(
        f"/api/v1/cinema/movies/{movie_id}/rating/",
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert response.status_code == 204, "User should receive 204"

    stmt = select(RatingMovieModel).where(RatingMovieModel.id == rating.id)
    result = await db_session.execute(stmt)
    rating_record = result.scalar_one_or_none()
    assert rating_record is None, "Rating should not exist in the database."
