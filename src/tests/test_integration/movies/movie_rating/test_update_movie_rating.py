import asyncio
from datetime import timedelta
from unittest.mock import patch

import pytest
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError

from src.models import RatingMovieModel, UserGroupModel, MovieModel, UserModel, UserGroupEnum


@pytest.mark.asyncio
async def test_update_movie_rating_returns_401_when_not_authenticated(client):
    """
    Verify that access is denied when the user is not authenticated.
    """
    response = await client.patch("/api/v1/cinema/movies/10/rating/")

    assert (
        response.status_code == 401
    ), "Expected status code 401 for an unauthenticated user."

    assert (
        response.json()["detail"] == "Not authenticated"
    ), "Unexpected error message for an unauthenticated user."


@pytest.mark.asyncio
async def test_update_movie_rating_returns_401_for_invalid_access_token(client):
    """
    Verify that users with an invalid access token cannot access the endpoint.
    """
    response = await client.patch(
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
async def test_update_movie_rating_returns_401_when_authenticated_user_does_not_exist(
    client, jwt_manager
):
    """
    Verify that access is denied when the user does not exist.
    """
    access_token = jwt_manager.create_access_token({"user_id": 17})

    response = await client.patch(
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
async def test_update_movie_rating_returns_401_for_expired_access_token(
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
@pytest.mark.parametrize(
    "rating, expected_detail",
    [
        (-1, "Input should be greater than or equal to 1"),
        (0,  "Input should be greater than or equal to 1"),
        (11,  "Input should be less than or equal to 10"),
    ],
)
async def test_update_movie_rating_returns_422_with_invalid_value(
    client,
    rating,
    expected_detail,
    seed_database,
    db_session,
    jwt_manager,
    seed_user_groups,
):
    """
    Test update a rating for the movie with invalid parameters.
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

    rating_record = RatingMovieModel(
        user_id=user.id,
        movie_id=movie_record.id,
        rating=5
    )

    db_session.add(rating_record)
    await db_session.commit()

    access_token = jwt_manager.create_access_token({"user_id": user.id})
    response = await client.patch(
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
async def test_update_movie_rating_returns_404_received_movie_id_not_found(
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
    payload = {"rating": 5}
    response = await client.patch(
        f"/api/v1/cinema/movies/{not_existing_movie_id}/rating/",
        headers={"Authorization": f"Bearer {access_token}"},
        json=payload,
    )

    assert (
        response.status_code == 404
    ), "Authenticated user should receive 404 Not found."
    assert response.json()["detail"] == "Movie was not found."


@pytest.mark.asyncio
async def test_update_movie_rating_returns_404_rating_not_found(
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
    payload = {"rating": 5}
    response = await client.patch(
        f"/api/v1/cinema/movies/{movie_record.id}/rating/",
        headers={"Authorization": f"Bearer {access_token}"},
        json=payload,
    )

    assert (
        response.status_code == 404
    ), "Authenticated user should receive 404 Not found."
    assert response.json()["detail"] == "Rating was not found."


@pytest.mark.asyncio
async def test_update_movie_rating_returns_200_success(
    client, db_session, jwt_manager, seed_user_groups, seed_database
):
    """
    Verify that an authenticated user can update own rating.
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

    rating_after = RatingMovieModel(
        user_id=user.id,
        movie_id=movie_record.id,
        rating=8,
    )
    db_session.add(rating_after)

    await db_session.commit()

    access_token = jwt_manager.create_access_token({"user_id": user.id})
    payload = {"rating": 2}
    rating_after_id = rating_after.id
    rating_after_update_at = rating_after.updated_at

    await asyncio.sleep(2)
    response = await client.patch(
        f"/api/v1/cinema/movies/{rating_after_id}/rating/",
        headers={"Authorization": f"Bearer {access_token}"},
        json=payload,
    )

    assert response.status_code == 200, "User should receive 200"
    response_data = response.json()
    assert response_data["rating"] == payload["rating"]

    db_session.expunge_all()

    stmt = select(RatingMovieModel).where(RatingMovieModel.id == rating_after_id)
    result = await db_session.execute(stmt)
    rating_before = result.scalar_one_or_none()
    assert rating_before is not None, "Rating should exist in the database."
    assert rating_before.rating == payload["rating"], "Rating should match"
    assert rating_before.updated_at != rating_after_update_at, "Updated at field should not match"


@pytest.mark.asyncio
async def test_update_movie_rating_returns_500_commit_error(
    client, db_session, jwt_manager, seed_user_groups, seed_database
):
    """
    Validates that the endpoint returns a 500 status code and an appropriate error message.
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
        rating=8,
    )
    db_session.add(rating)
    await db_session.commit()

    access_token = jwt_manager.create_access_token({"user_id": user.id})

    with patch(
        "routes.movies.AsyncSession.commit",
        side_effect=SQLAlchemyError
    ):
        response = await client.patch(
            url=f"/api/v1/cinema/movies/{rating.id}/rating/",
            json={"rating": 2},
            headers={"Authorization": f"Bearer {access_token}"},
        )
    assert response.status_code == 500, "Expected status code 500"
    assert (
        response.json()["detail"] == "An error occurred during rating updating."
    ), "Unexpected error message for SQLAlchemyError."
