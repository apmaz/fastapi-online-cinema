from datetime import timedelta
from decimal import Decimal

import pytest
from sqlalchemy import select
from sqlalchemy.orm import joinedload

from src.models import (
    UserGroupModel,
    UserGroupEnum,
    MovieModel,
    UserModel,
    MovieReactionModel,
    ReactionEnum,
    FavoriteMovieModel
)


@pytest.mark.asyncio
async def test_get_movie_from_favorite_by_id_returns_401_when_not_authenticated(client):
    """
    Verify that access is denied when the user is not authenticated.
    """

    response = await client.get("/api/v1/cinema/me/favorites/10/")

    assert (
        response.status_code == 401
    ), "Expected status code 401 for an unauthenticated user."

    assert (
        response.json()["detail"] == "Not authenticated"
    ), "Unexpected error message for an unauthenticated user."


@pytest.mark.asyncio
async def test_get_movie_from_favorite_by_id_returns_401_for_invalid_access_token(client):
    """
    Verify that users with an invalid access token cannot access the endpoint.
    """
    response = await client.get(
        "/api/v1/cinema/me/favorites/10/",
        headers={"Authorization": f"Bearer invalid_access_token"},
    )

    assert (
        response.status_code == 401
    ), "Expected status code 401 for an invalid access token."

    assert (
        response.json()["detail"] == "Invalid token."
    ), "Unexpected error message for an invalid token."


@pytest.mark.asyncio
async def test_get_movie_from_favorite_by_id_returns_401_when_authenticated_user_does_not_exist(
    client, jwt_manager
):
    """
    Verify that access is denied when the user does not exist.
    """
    access_token = jwt_manager.create_access_token({"user_id": 17})

    response = await client.get(
        "/api/v1/cinema/me/favorites/10/",
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert (
        response.status_code == 401
    ), "Expected status code 401 when the user does not exist."

    assert (
        response.json()["detail"] == "User does not exist."
    ), "Unexpected error message for a nonexistent user."


@pytest.mark.asyncio
async def test_get_movie_from_favorite_by_id_returns_401_for_expired_access_token(
    client,
    jwt_manager,
):
    """
    Verify that users with an expired access token cannot access the endpoint.
    """
    access_token = jwt_manager.create_access_token(
        {"user_id": 17}, expires_delta=timedelta(days=-1)
    )
    response = await client.get(
        "/api/v1/cinema/me/favorites/10/",
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert (
        response.status_code == 401
    ), "Expected status code 401 for token has expired."

    assert (
        response.json()["detail"] == "Token has expired."
    ), "Unexpected error message for token has expired."


@pytest.mark.asyncio
async def test_get_movie_from_favorites_by_id_returns_200_success(
    client, db_session, jwt_manager, seed_user_groups, seed_database
):
    """
    Verify that an authenticated user can access the endpoint and retrieve a movie by ID.
    """
    stmt = select(UserGroupModel).where(UserGroupModel.name == UserGroupEnum.USER)
    result = await db_session.execute(stmt)
    user_group = result.scalar_one_or_none()
    assert user_group is not None, "Default user group should exist."

    stmt = select(MovieModel).limit(1)
    result = await db_session.execute(stmt)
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

    movie_id = movie_record.id

    favorite_movie = FavoriteMovieModel(user_id=user.id, movie_id=movie_id)

    db_session.add(favorite_movie)
    await db_session.commit()

    access_token = jwt_manager.create_access_token({"user_id": user.id})

    response = await client.get(
        f"/api/v1/cinema/me/favorites/{movie_id}/",
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert response.status_code == 200, "Authenticated user should receive 200"
    response_data = response.json()

    stmt = (
        select(MovieModel)
        .options(
            joinedload(MovieModel.certification),
            joinedload(MovieModel.genres),
            joinedload(MovieModel.stars),
            joinedload(MovieModel.directors),
        )
        .where(MovieModel.id == movie_id)
    )
    result = await db_session.execute(stmt)
    movie = result.scalars().first()

    assert movie is not None, "Movie should exist in the database."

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
        assert response_data[field] == getattr(
            movie, field
        ), f"Movie {field} should match."

    assert Decimal(response_data["price"]) == getattr(
        movie, "price"
    ), "Movie price should match."

    assert (
        "like_reaction" in response_data
    ), "Like reaction field should be in response data"
    assert (
        "dislike_reaction" in response_data
    ), "Dislike reaction field should be in response data"
    assert (
        "average_rating" in response_data
    ), "Average rating field should be in response data"

    assert response_data["certification"]["name"] == movie.certification.name

    actual_genres = sorted(response_data["genres"], key=lambda x: x["name"])
    expected_genres = sorted(
        [{"name": genre.name} for genre in movie.genres], key=lambda x: x["name"]
    )
    assert actual_genres == expected_genres, "Genres do not much"

    actual_stars = sorted(response_data["stars"], key=lambda x: x["name"])
    expected_stars = sorted(
        [{"name": star.name} for star in movie.stars], key=lambda x: x["name"]
    )
    assert actual_stars == expected_stars, "Stars do not much"

    actual_directors = sorted(response_data["directors"], key=lambda x: x["name"])
    expected_directors = sorted(
        [{"name": director.name} for director in movie.directors],
        key=lambda x: x["name"],
    )
    assert actual_directors == expected_directors, "Directors do not much"


@pytest.mark.asyncio
async def test_get_movie_from_favorites_by_id_returns_404_received_id_not_found(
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

    not_existing_movie_id = 17
    access_token = jwt_manager.create_access_token({"user_id": user.id})
    url = f"/api/v1/cinema/me/favorites/{not_existing_movie_id}/"
    response = await client.get(
        url=url,
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert response.status_code == 404, "User should receive 404"
    assert response.json()["detail"] == "Movie with the given ID not found in user's favorite movies."


@pytest.mark.asyncio
async def test_get_movie_from_favorite_by_id_returns_200_like_and_dislike_counts(
    client, db_session, jwt_manager, seed_user_groups, seed_database
):
    """
    Verify that the response contains the correct like and dislike reaction counts.
    """
    stmt = select(UserGroupModel).where(UserGroupModel.name == UserGroupEnum.USER)
    result = await db_session.execute(stmt)
    user_group = result.scalar_one_or_none()
    assert user_group is not None, "Default user group should exist."

    stmt = select(MovieModel)
    result = await db_session.execute(stmt)
    movie_record = result.scalars().first()
    assert movie_record is not None, "Movie should exist in the database."

    current_user = UserModel.create(
        email="test_current_user@example.com",
        raw_password="StrongPassword123!",
        group_id=user_group.id,
    )
    current_user.is_active = True

    user = UserModel.create(
        email="testuser@example.com",
        raw_password="StrongPassword123!",
        group_id=user_group.id,
    )
    user.is_active = True

    db_session.add_all((current_user, user))
    await db_session.commit()

    favorite_movie = FavoriteMovieModel(user_id=current_user.id, movie_id=movie_record.id)

    db_session.add(favorite_movie)
    await db_session.commit()

    like_reaction = MovieReactionModel(
        user_id=current_user.id,
        movie_id=movie_record.id,
        value=ReactionEnum.LIKE
    )
    dislike_reaction = MovieReactionModel(
        user_id=user.id,
        movie_id=movie_record.id,
        value=ReactionEnum.DISLIKE
    )
    db_session.add_all((like_reaction, dislike_reaction))

    await db_session.commit()

    access_token = jwt_manager.create_access_token({"user_id": current_user.id})

    response = await client.get(
        f"/api/v1/cinema/me/favorites/{movie_record.id}/",
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert response.status_code == 200, "Authenticated user should receive 200"
    response_data = response.json()

    assert response_data["like_reaction"] == 1, "Like reaction value should be equal 1 in response data"
    assert response_data["dislike_reaction"] == 1, "Dislike reaction value should be equal 1 in response data"
