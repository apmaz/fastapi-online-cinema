from datetime import timedelta

import pytest
from sqlalchemy import select, func

from src.models import UserGroupModel, UserGroupEnum, MovieModel, UserModel, FavoriteMovieModel


@pytest.mark.asyncio
async def test_get_favorite_movie_list_returns_401_when_not_authenticated(client):
    """
    Verify that access is denied when the user is not authenticated.
    """

    response = await client.get("/api/v1/cinema/me/favorites/")

    assert (
        response.status_code == 401
    ), "Expected status code 401 for an unauthenticated user."

    assert (
        response.json()["detail"] == "Not authenticated"
    ), "Unexpected error message for an unauthenticated user."


@pytest.mark.asyncio
async def test_get_favorite_movie_list_returns_401_for_invalid_access_token(client):
    """
    Verify that users with an invalid access token cannot access the endpoint.
    """
    response = await client.get(
        "/api/v1/cinema/me/favorites/",
        headers={"Authorization": f"Bearer invalid_access_token"},
    )

    assert (
        response.status_code == 401
    ), "Expected status code 401 for an invalid access token."

    assert (
        response.json()["detail"] == "Invalid token."
    ), "Unexpected error message for an invalid token."


@pytest.mark.asyncio
async def test_get_favorite_movie_list_returns_401_when_authenticated_user_does_not_exist(
    client, jwt_manager
):
    """
    Verify that access is denied when the user does not exist.
    """
    access_token = jwt_manager.create_access_token({"user_id": 17})

    response = await client.get(
        "/api/v1/cinema/me/favorites/",
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert (
        response.status_code == 401
    ), "Expected status code 401 when the user does not exist."

    assert (
        response.json()["detail"] == "User does not exist."
    ), "Unexpected error message for a nonexistent user."


@pytest.mark.asyncio
async def test_get_favorite_movie_list_returns_401_for_expired_access_token(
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
        "/api/v1/cinema/me/favorites/",
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert (
        response.status_code == 401
    ), "Expected status code 401 for token has expired."

    assert (
        response.json()["detail"] == "Token has expired."
    ), "Unexpected error message for token has expired."


@pytest.mark.asyncio
async def test_get_favorite_movies_list_returns_200_default_parameters(
    client, db_session, jwt_manager, seed_user_groups, seed_database
):
    """
    Test the `/me/favoites/` endpoint with default pagination parameters.
    """
    stmt = select(UserGroupModel).where(UserGroupModel.name == UserGroupEnum.USER)
    result = await db_session.execute(stmt)
    user_group = result.scalar_one_or_none()
    assert user_group is not None, "Default user group should exist."

    stmt = select(MovieModel).limit(5)
    result = await db_session.execute(stmt)
    movies_record = result.scalars()
    assert movies_record is not None, "Movie should exist in the database."

    user = UserModel.create(
        email="testuser@example.com",
        raw_password="StrongPassword123!",
        group_id=user_group.id,
    )
    user.is_active = True
    db_session.add(user)

    await db_session.commit()

    for movie in movies_record:
        favorite_movie = FavoriteMovieModel(user_id=user.id, movie_id=movie.id)
        db_session.add(favorite_movie)

    await db_session.commit()

    access_token = jwt_manager.create_access_token({"user_id": user.id})
    response = await client.get(
        f"/api/v1/cinema/me/favorites/",
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert response.status_code == 200, "Authenticated user should receive 200"
    response_data = response.json()

    assert (
        len(response_data["favorites"]) == 5
    ), "Expected 5 favorite movies in the response, but got a different count"

    assert (
        response_data["total_pages"] > 0
    ), "Expected total_pages > 0, but got a non-positive value"
    assert (
        response_data["total_items"] > 0
    ), "Expected total_items > 0, but got a non-positive value"

    assert (
        response_data["prev_page"] is None
    ), "Expected prev_page to be None on the first page, but got a value"

    if response_data["total_pages"] > 1:
        assert (
            response_data["next_page"] is not None
        ), "Expected next_page to be present when total_pages > 1, but got None"


@pytest.mark.asyncio
async def test_get_favorite_movies_list_returns_200_with_custom_parameters(
    client, seed_database, db_session, jwt_manager, seed_user_groups
):
    """
    Test the `/me/favorites/` endpoint with custom pagination parameters.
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

    stmt = select(MovieModel).limit(10)
    result = await db_session.execute(stmt)
    movies_record = result.scalars()
    assert movies_record is not None, "Movie should exist in the database."

    for movie in movies_record:
        favorite_movie = FavoriteMovieModel(user_id=user.id, movie_id=movie.id)
        db_session.add(favorite_movie)

    await db_session.commit()

    page = 2
    per_page = 5

    access_token = jwt_manager.create_access_token({"user_id": user.id})
    response = await client.get(
        f"/api/v1/cinema/me/favorites/?page={page}&per_page={per_page}",
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert (
        response.status_code == 200
    ), f"Expected status code 200, but got {response.status_code}"

    response_data = response.json()

    assert (
        len(response_data["favorites"]) == per_page
    ), f"Expected {per_page} favorite movies in the response, but got {len(response_data['movies'])}"

    assert (
        response_data["total_pages"] > 0
    ), "Expected total_pages > 0, but got a non-positive value"
    assert (
        response_data["total_items"] > 0
    ), "Expected total_items > 0, but got a non-positive value"

    if page > 1:
        assert (
            response_data["prev_page"]
            == f"/cinema/me/favorites/?page={page - 1}&per_page={per_page}"
        ), (
            f"Expected prev_page to be '/cinema/me/favorites/?page={page - 1}&per_page={per_page}', "
            f"but got {response_data['prev_page']}"
        )

    if page < response_data["total_pages"]:
        assert (
            response_data["next_page"]
            == f"/cinema/me/favorites/?page={page + 1}&per_page={per_page}"
        ), (
            f"Expected next_page to be '/cinema/me/favorites/?page={page + 1}&per_page={per_page}', "
            f"but got {response_data['next_page']}"
        )
    else:
        assert (
            response_data["next_page"] is None
        ), "Expected next_page to be None on the last page, but got a value"


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "page, per_page, expected_detail",
    [
        (0, 10, "Input should be greater than or equal to 1"),
        (1, 0, "Input should be greater than or equal to 1"),
        (0, 0, "Input should be greater than or equal to 1"),
    ],
)
async def test_get_favorite_movies_list_returns_422_with_invalid_page_and_per_page(
    client,
    page,
    per_page,
    expected_detail,
    db_session,
    jwt_manager,
    seed_user_groups,
):
    """
    Test the `/me/favorites/` endpoint with invalid `page` and `per_page` parameters.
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
    response = await client.get(
        f"/api/v1/cinema/me/favorites/?page={page}&per_page={per_page}",
        headers={"Authorization": f"Bearer {access_token}"},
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
async def test_get_favorite_movies_list_returns_200_with_per_page_maximum_allowed_value(
    client, db_session, jwt_manager, seed_user_groups, seed_database
):
    """
    Test the `/me/favorites/` endpoint with the maximum allowed `per_page` value.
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
    response = await client.get(
        f"/api/v1/cinema/me/favorites/?page=1&per_page=20",
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert (
        response.status_code == 200
    ), f"Expected status code 200, but got {response.status_code}"

    response_data = response.json()

    assert "favorites" in response_data, "Response missing 'favorites' field."
    assert (
        len(response_data["favorites"]) <= 20
    ), f"Expected at most 20 favorites movies, but got {len(response_data['movies'])}"


@pytest.mark.asyncio
async def test_get_favorite_movies_list_returns_200_with_pagination(
    client, db_session, seed_database, jwt_manager, seed_user_groups
):
    """
    Test the `/me/favorites/` endpoint with pagination parameters.

    Verifies the following:
    - The response status code is 200.
    - Total items and total pages match the expected values from the database.
    - The favorite movies returned match the expected favorite movies for the given page and per_page.
    - The `prev_page` and `next_page` links are correct.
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

    stmt = select(MovieModel).limit(10)
    result = await db_session.execute(stmt)
    movies_record = result.scalars()
    assert movies_record is not None, "Movie should exist in the database."

    for movie in movies_record:
        favorite_movie = FavoriteMovieModel(user_id=user.id, movie_id=movie.id)
        db_session.add(favorite_movie)

    await db_session.commit()

    page = 2
    per_page = 5
    offset = (page - 1) * per_page

    access_token = jwt_manager.create_access_token({"user_id": user.id})
    response = await client.get(
        f"/api/v1/cinema/me/favorites/?page={page}&per_page={per_page}",
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert (
        response.status_code == 200
    ), f"Expected status code 200, but got {response.status_code}"

    response_data = response.json()

    count_stmt = select(func.count(FavoriteMovieModel.id)).where(FavoriteMovieModel.user_id == user.id)
    count_result = await db_session.execute(count_stmt)
    total_items = count_result.scalar_one()

    total_pages = (total_items + per_page - 1) // per_page

    assert response_data["total_items"] == total_items, "Total items mismatch."
    assert response_data["total_pages"] == total_pages, "Total pages mismatch."

    stmt = (
        select(MovieModel).order_by(MovieModel.id.asc()).offset(offset).limit(per_page)
    )
    result = await db_session.execute(stmt)
    expected_movies = result.scalars().all()

    expected_movie_ids = [movie.id for movie in expected_movies]
    returned_movie_ids = [movie["id"] for movie in response_data["favorites"]]

    assert expected_movie_ids == returned_movie_ids, "Movies on the page mismatch."

    expected_prev_page = (
        f"/cinema/me/favorites/?page={page - 1}&per_page={per_page}" if page > 1 else None
    )
    expected_next_page = (
        f"/cinema/me/favorites/?page={page + 1}&per_page={per_page}"
        if page < total_pages
        else None
    )

    assert (
        response_data["prev_page"] == expected_prev_page
    ), "Previous page link mismatch."
    assert response_data["next_page"] == expected_next_page, "Next page link mismatch."


@pytest.mark.asyncio
async def test_get_favorite_movies_list_returns_200_fields_match_schema(
    client, db_session, seed_database, seed_user_groups, jwt_manager
):
    """
    Test that each favorite movie in the response matches the fields defined in `MovieListItemSchema`.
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

    stmt = select(MovieModel).limit(10)
    result = await db_session.execute(stmt)
    movies_record = result.scalars()
    assert movies_record is not None, "Movie should exist in the database."

    for movie in movies_record:
        favorite_movie = FavoriteMovieModel(user_id=user.id, movie_id=movie.id)
        db_session.add(favorite_movie)

    await db_session.commit()

    access_token = jwt_manager.create_access_token({"user_id": user.id})
    response = await client.get(
        "/api/v1/cinema/me/favorites/?page=1&per_page=10",
        headers={"Authorization": f"Bearer {access_token}"},
    )
    assert (
        response.status_code == 200
    ), f"Expected status code 200, but got {response.status_code}"

    response_data = response.json()

    assert "favorites" in response_data, "Response missing 'favorites' field."

    expected_fields = {
        "id",
        "name",
        "year",
        "time",
        "imdb",
        "votes",
        "meta_score",
        "gross",
        "description",
        "price",
        "genres",
        "stars",
        "directors",
    }

    for movie in response_data["favorites"]:
        assert set(movie.keys()) == expected_fields, (
            f"Movie fields do not match schema."
            f"Expected: {expected_fields}, but got: {set(movie.keys())}"
        )
