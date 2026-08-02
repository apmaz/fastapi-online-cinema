import pytest
from sqlalchemy import select

from src.models import UserGroupModel, UserGroupEnum, UserModel, MovieModel, FavoriteMovieModel


@pytest.mark.asyncio
async def test_get_favorite_movies_list_with_sorted_by_id_asc(
    client, db_session, seed_database, seed_user_groups, jwt_manager
):
    """
    Test that movies are returned sorted by `id` in ascending order
    and match the expected data from the database.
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

    stmt = (
        select(MovieModel)
        .join(MovieModel.favorite_movies)
        .where(FavoriteMovieModel.user_id == user.id)
        .order_by(MovieModel.id.asc()).limit(10)
    )

    result = await db_session.execute(stmt)
    expected_movies = result.scalars().all()

    expected_movie_ids = [movie.id for movie in expected_movies]
    returned_movie_ids = [movie["id"] for movie in response_data["favorites"]]

    assert returned_movie_ids == expected_movie_ids, (
        f"Movies are not sorted by `id` in descending order. "
        f"Expected: {expected_movie_ids}, but got: {returned_movie_ids}"
    )


@pytest.mark.asyncio
async def test_get_favorite_movies_list_with_sorted_by_price(
    client, db_session, jwt_manager, seed_database, seed_user_groups
):
    """
    Test that verifies sorting movies by price.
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
    sorted_by_value = "price"
    per_page = 10
    response = await client.get(
        f"/api/v1/cinema/me/favorites/?page=1&per_page={per_page}&sort_by={sorted_by_value}",
        headers={"Authorization": f"Bearer {access_token}"},
    )
    assert (
        response.status_code == 200
    ), f"Expected status code 200, but got {response.status_code}"

    response_data = response.json()

    order_by = MovieModel.default_order_by(attr=sorted_by_value, order_by="asc")
    stmt = (
        select(MovieModel)
        .join(MovieModel.favorite_movies)
        .where(FavoriteMovieModel.user_id == user.id)
        .order_by(*order_by).limit(per_page)
    )
    result = await db_session.execute(stmt)
    movies_sorted_by_price = result.scalars().all()

    assert len(movies_sorted_by_price) == len(
        response_data["favorites"]
    ), "Length of sorted movies and response movies should match."

    for i in range(len(response_data["favorites"])):
        assert response_data["favorites"][i]["id"] == getattr(
            movies_sorted_by_price[i], "id"
        )
        assert response_data["favorites"][i]["name"] == getattr(
            movies_sorted_by_price[i], "name"
        )
        assert response_data["favorites"][i]["year"] == getattr(
            movies_sorted_by_price[i], "year"
        )


@pytest.mark.asyncio
async def test_get_favorite_movies_list_with_sorted_by_year(
    client, db_session, jwt_manager, seed_database, seed_user_groups
):
    """
    Test that verifies sorting movies by year.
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
    sorted_by_value = "year"
    per_page = 10
    response = await client.get(
        f"/api/v1/cinema/me/favorites/?page=1&per_page={per_page}&sort_by={sorted_by_value}",
        headers={"Authorization": f"Bearer {access_token}"},
    )
    assert (
        response.status_code == 200
    ), f"Expected status code 200, but got {response.status_code}"

    response_data = response.json()

    order_by = MovieModel.default_order_by(attr=sorted_by_value, order_by="asc")
    stmt = (
        select(MovieModel)
        .join(MovieModel.favorite_movies)
        .where(FavoriteMovieModel.user_id == user.id)
        .order_by(*order_by).limit(per_page)
    )
    result = await db_session.execute(stmt)
    movies_sorted_by_year = result.scalars().all()


    assert len(movies_sorted_by_year) == len(
        response_data["favorites"]
    ), "Length of sorted movies and response movies should match."

    for i in range(len(response_data["favorites"])):
        assert response_data["favorites"][i]["id"] == getattr(
            movies_sorted_by_year[i], "id"
        )
        assert response_data["favorites"][i]["name"] == getattr(
            movies_sorted_by_year[i], "name"
        )
        assert response_data["favorites"][i]["year"] == getattr(
            movies_sorted_by_year[i], "year"
        )


@pytest.mark.asyncio
async def test_get_favorite_movies_list_with_sorted_by_votes(
    client, db_session, jwt_manager, seed_database, seed_user_groups
):
    """
    Test that verifies sorting movies by votes.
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
    sorted_by_value = "votes"
    per_page = 10
    response = await client.get(
        f"/api/v1/cinema/me/favorites/?page=1&per_page={per_page}&sort_by={sorted_by_value}",
        headers={"Authorization": f"Bearer {access_token}"},
    )
    assert (
        response.status_code == 200
    ), f"Expected status code 200, but got {response.status_code}"

    response_data = response.json()

    order_by = MovieModel.default_order_by(attr=sorted_by_value, order_by="asc")
    stmt = (
        select(MovieModel)
        .join(MovieModel.favorite_movies)
        .where(FavoriteMovieModel.user_id == user.id)
        .order_by(*order_by)
        .limit(per_page)
    )
    result = await db_session.execute(stmt)
    movies_sorted_by_votes = result.scalars().all()

    assert len(movies_sorted_by_votes) == len(
        response_data["favorites"]
    ), "Length of sorted movies and response movies should match."

    for i in range(len(response_data["favorites"])):
        assert response_data["favorites"][i]["id"] == getattr(
            movies_sorted_by_votes[i], "id"
        )
        assert response_data["favorites"][i]["name"] == getattr(
            movies_sorted_by_votes[i], "name"
        )
        assert response_data["favorites"][i]["year"] == getattr(
            movies_sorted_by_votes[i], "year"
        )
        assert response_data["favorites"][i]["votes"] == getattr(
            movies_sorted_by_votes[i], "votes"
        )


@pytest.mark.asyncio
async def test_get_favorite_movies_list_returns_400_invalid_sorted_by_value(
    client, db_session, jwt_manager, seed_database, seed_user_groups
):
    """
    Test that returns a 400 error for an invalid sort_by value.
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
    invalid_sorted_by_value = "time"
    response = await client.get(
        f"/api/v1/cinema/me/favorites/?page=1&per_page=10&sort_by={invalid_sorted_by_value}",
        headers={"Authorization": f"Bearer {access_token}"},
    )
    assert (
        response.status_code == 400
    ), f"Expected status code 400, but got {response.status_code}"

    response_data = response.json()
    assert (
        response_data["detail"]
        == "Invalid 'sort_by' value. Please enter one of correct value (price, year, votes).",
        "Unexpected error message for invalid sort_by value.",
    )
