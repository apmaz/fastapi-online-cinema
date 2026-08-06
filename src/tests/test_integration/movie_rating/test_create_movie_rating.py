import datetime
from datetime import timedelta
from unittest.mock import patch

import pytest
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError

from src.models import UserGroupModel, UserGroupEnum, MovieModel, UserModel, RatingMovieModel


@pytest.mark.asyncio
async def test_create_movie_rating_returns_401_when_not_authenticated(client):
    """
    Verify that access is denied when the user is not authenticated.
    """

    response = await client.post("/api/v1/cinema/movies/1/rating/")

    assert (
        response.status_code == 401
    ), "Expected status code 401 for an unauthenticated user."

    assert (
        response.json()["detail"] == "Not authenticated"
    ), "Unexpected error message for an unauthenticated user."


@pytest.mark.asyncio
async def test_create_movie_rating_returns_401_for_invalid_access_token(client):
    """
    Verify that users with an invalid access token cannot access the endpoint.
    """
    response = await client.post(
        "/api/v1/cinema/movies/1/rating/",
        headers={"Authorization": f"Bearer invalid_access_token"},
    )

    assert (
        response.status_code == 401
    ), "Expected status code 401 for an invalid access token."

    assert (
        response.json()["detail"] == "Invalid token."
    ), "Unexpected error message for an invalid token."


@pytest.mark.asyncio
async def test_create_movie_rating_returns_401_when_authenticated_user_does_not_exist(
    client, jwt_manager
):
    """
    Verify that access is denied when the user does not exist.
    """
    access_token = jwt_manager.create_access_token({"user_id": 17})

    response = await client.post(
        "/api/v1/cinema/movies/1/rating/",
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert (
        response.status_code == 401
    ), "Expected status code 401 when the user does not exist."

    assert (
        response.json()["detail"] == "User does not exist."
    ), "Unexpected error message for a nonexistent user."


@pytest.mark.asyncio
async def test_create_movie_rating_returns_401_for_expired_access_token(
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
        "/api/v1/cinema/movies/1/rating/",
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert (
        response.status_code == 401
    ), "Expected status code 401 for token has expired."

    assert (
        response.json()["detail"] == "Token has expired."
    ), "Unexpected error message for token has expired."


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "rating, expected_detail",
    [
        (-1, "Input should be greater than or equal to 1"),
        (0,  "Input should be greater than or equal to 1"),
        (11,  "Input should be less than or equal to 10"),
    ],
)
async def test_create_movie_rating_returns_422_with_invalid_value(
    client,
    rating,
    expected_detail,
    seed_database,
    db_session,
    jwt_manager,
    seed_user_groups,
):
    """
    Test create a rating for the movie with invalid parameters.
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
        email="testuser@example.com",
        raw_password="StrongPassword123!",
        group_id=user_group.id,
    )
    user.is_active = True

    db_session.add(user)
    await db_session.commit()

    access_token = jwt_manager.create_access_token({"user_id": user.id})
    response = await client.post(
        url=f"/api/v1/cinema/movies/{movie_record.id}/rating/",
        headers={"Authorization": f"Bearer {access_token}"},
        json={"rating": rating},
    )

    assert (
        response.status_code == 422
    ), f"Expected status code 422 for invalid parameters, but got {response.status_code}"

    response_data = response.json()

    assert (
        "detail" in response_data
    ), "Expected 'detail' in the response, but it was missing"

    assert any(
        expected_detail in error["msg"] for error in response_data["detail"]
    ), f"Expected error message '{expected_detail}' in the response details, but got {response_data['detail']}"


@pytest.mark.asyncio
async def test_create_movie_rating_returns_200_success(
    client, db_session, jwt_manager, seed_user_groups, seed_database
):
    """
    Verify that an authenticated user can create a rating for movie.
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
        email="testuser@example.com",
        raw_password="StrongPassword123!",
        group_id=user_group.id,
    )
    user.is_active = True
    db_session.add(user)
    await db_session.commit()

    access_token = jwt_manager.create_access_token({"user_id": user.id})
    movie_id = movie_record.id
    user_id = user.id
    payload = {
        "rating": 5,
    }
    url = f"/api/v1/cinema/movies/{movie_id}/rating/"
    response = await client.post(
        url=url,
        headers={"Authorization": f"Bearer {access_token}"},
        json=payload,
    )

    assert response.status_code == 200, "User should receive 200."
    response_data = response.json()

    assert response_data["id"] is not None, "Id should not be none."
    assert response_data["created_at"] is not None, "Created_at field should not be none."
    assert response_data["updated_at"] is not None, "Updated_at field should not be none."
    assert response_data["user_id"] == user_id, "User ID mismatch."
    assert response_data["movie_id"] == movie_id, "Movie ID mismatch."
    assert response_data["rating"] == payload["rating"], "Rating mismatch."

    stmt = select(RatingMovieModel).where(
        RatingMovieModel.id == response_data["id"],
    )
    result = await db_session.execute(stmt)
    rating_record = result.scalar_one_or_none()
    assert rating_record is not None, "Rating should exist in the database."

    assert response_data["id"] == rating_record.id, "Id should not be none."
    assert (
            datetime.datetime.fromisoformat(
                response_data["created_at"].replace("Z", "+00:00")
            ) == rating_record.created_at
    ), "Created_at field should not be none."
    assert (
            datetime.datetime.fromisoformat(
                response_data["updated_at"].replace("Z", "+00:00")
            ) == rating_record.updated_at
    ), "Updated_at field should not be none."
    assert response_data["rating"] == rating_record.rating, "Rating value mismatch."
    assert response_data["user_id"] == rating_record.user_id, "User ID mismatch."
    assert response_data["movie_id"] == rating_record.movie_id, "Movie ID mismatch."


@pytest.mark.asyncio
async def test_create_movie_rating_returns_404_received_movie_id_not_found(
    client, db_session, jwt_manager, seed_user_groups,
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
    not_existing_movie_id = 1
    payload = {
        "rating": 6,
    }
    url = f"/api/v1/cinema/movies/{not_existing_movie_id}/rating/"
    response = await client.post(
        url=url,
        headers={"Authorization": f"Bearer {access_token}"},
        json=payload,
    )

    assert response.status_code == 404, "User should receive 404."
    assert response.json()["detail"] == "Movie with the given ID was not found."


@pytest.mark.asyncio
async def test_create_movie_rating_returns_409_rating_already_exists(
    client, db_session, jwt_manager, seed_user_groups, seed_database
):
    """
    Verify that the endpoint returns an HTTP 400 error if a rating already exists for the received movie.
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
        email="testuser@example.com",
        raw_password="StrongPassword123!",
        group_id=user_group.id,
    )
    user.is_active = True
    db_session.add(user)
    await db_session.commit()

    rating = RatingMovieModel(user_id=user.id, movie_id=movie_record.id, rating=4)
    db_session.add(rating)
    await db_session.commit()

    access_token = jwt_manager.create_access_token({"user_id": user.id})
    movie_id = movie_record.id
    payload = {
        "rating": 7,
    }
    url = f"/api/v1/cinema/movies/{movie_id}/rating/"
    response = await client.post(
        url=url,
        headers={"Authorization": f"Bearer {access_token}"},
        json=payload,
    )

    assert response.status_code == 409, "User should receive 409."
    assert response.json()["detail"] == "You have already rated this movie"


@pytest.mark.asyncio
async def test_create_movie_rating_returns_500_commit_error(
    client, db_session, jwt_manager, seed_user_groups, seed_database
):
    """
    Validates that the endpoint returns a 500 status code and an appropriate error message.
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
        email="testuser@example.com",
        raw_password="StrongPassword123!",
        group_id=user_group.id,
    )
    user.is_active = True
    db_session.add(user)
    await db_session.commit()

    access_token = jwt_manager.create_access_token({"user_id": user.id})
    movie_id = movie_record.id
    user_id = user.id
    payload = {
        "rating": 7,
    }
    url = f"/api/v1/cinema/movies/{movie_id}/rating/"
    with patch("routes.movies.AsyncSession.commit", side_effect=SQLAlchemyError):
        response = await client.post(
            url=url,
            json=payload,
            headers={"Authorization": f"Bearer {access_token}"},
        )

    assert (
        response.status_code == 500
    ), "Expected status code 500 for database commit error."
    assert (
        response.json()["detail"] == "An error occurred during rating creating.",
    ), "Unexpected error message for database commit error."

    stmt = select(RatingMovieModel).where(
        RatingMovieModel.user_id == user_id,
        RatingMovieModel.movie_id == movie_id,
        RatingMovieModel.rating == payload["rating"]
    )
    result = await db_session.execute(stmt)
    rating = result.scalar_one_or_none()
    assert rating is None, "Rating should not exist in the database."
