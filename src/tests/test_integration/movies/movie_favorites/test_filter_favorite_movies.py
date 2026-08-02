import pytest
from sqlalchemy import select, func

from src.models import UserGroupModel, UserGroupEnum, MovieModel, UserModel, FavoriteMovieModel


@pytest.mark.asyncio
async def test_get_favorite_movies_list_with_filter_by_year(
    client, db_session, jwt_manager, seed_database, seed_user_groups
):
    """
    Test that verifies filtering favorite movies by year.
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

    stmt = (
        select(MovieModel)
        .join(MovieModel.favorite_movies)
        .where(FavoriteMovieModel.user_id == user.id)
        .limit(1)
    )
    result = await db_session.execute(stmt)
    favorite_movie = result.scalars().first()
    assert favorite_movie is not None, "Movie should exist in the database."

    access_token = jwt_manager.create_access_token({"user_id": user.id})
    filter_by_year = favorite_movie.year
    response = await client.get(
        f"/api/v1/cinema/me/favorites/?page=1&per_page=10&year={filter_by_year}",
        headers={"Authorization": f"Bearer {access_token}"},
    )
    assert (
        response.status_code == 200
    ), f"Expected status code 200, but got {response.status_code}"

    response_data = response.json()

    count_stmt = (select(func.count(MovieModel.id))
    .join(MovieModel.favorite_movies)
    .where(FavoriteMovieModel.user_id == user.id,MovieModel.year == filter_by_year))

    result = await db_session.execute(count_stmt)
    actual_count = result.scalar_one()

    assert actual_count >= 1, "Actual count should be greater than 0"
    assert actual_count == response_data["total_items"], "Count movies mismatch."

    for movie in response_data["favorites"]:
        assert (
            movie["year"] == filter_by_year
        ), "Movie year should match the filter year."


@pytest.mark.asyncio
async def test_get_favorite_movies_list_with_filter_by_imdb(
    client, db_session, jwt_manager, seed_database, seed_user_groups
):
    """
    Test that verifies filtering favorite movies by imdb.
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

    stmt = (
        select(MovieModel)
        .join(MovieModel.favorite_movies)
        .where(FavoriteMovieModel.user_id == user.id)
        .limit(1)
    )
    result = await db_session.execute(stmt)
    favorite_movie = result.scalars().first()
    assert favorite_movie is not None, "Movie should exist in the database."

    access_token = jwt_manager.create_access_token({"user_id": user.id})
    filter_by_imdb = favorite_movie.imdb
    response = await client.get(
        f"/api/v1/cinema/me/favorites/?page=1&per_page=10&imdb={filter_by_imdb}",
        headers={"Authorization": f"Bearer {access_token}"},
    )
    assert (
        response.status_code == 200
    ), f"Expected status code 200, but got {response.status_code}"

    response_data = response.json()

    count_stmt = (
        select(func.count(MovieModel.id))
        .join(MovieModel.favorite_movies)
        .where(FavoriteMovieModel.user_id == user.id, MovieModel.imdb >= filter_by_imdb)
    )

    result = await db_session.execute(count_stmt)
    actual_count = result.scalar_one()

    assert actual_count >= 1, "Actual count should be greater than 0"
    assert actual_count == response_data["total_items"], "Count movies mismatch."

    for movie in response_data["favorites"]:
        assert (
            movie["imdb"] >= filter_by_imdb
        ), "Movie imdb should match the filter imdb."
