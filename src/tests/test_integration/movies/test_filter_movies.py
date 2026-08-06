import pytest
from sqlalchemy import select, func

from src.models import UserGroupModel, UserGroupEnum, MovieModel, UserModel


@pytest.mark.asyncio
async def test_get_movies_list_with_filter_by_year(
    client, db_session, jwt_manager, seed_database, seed_user_groups
):
    """
    Test that verifies filtering movies by year.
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

    access_token = jwt_manager.create_access_token({"user_id": user.id})
    filter_by_year = movie_record.year
    response = await client.get(
        f"/api/v1/cinema/movies/?page=1&per_page=10&year={filter_by_year}",
        headers={"Authorization": f"Bearer {access_token}"},
    )
    assert (
        response.status_code == 200
    ), f"Expected status code 200, but got {response.status_code}"

    response_data = response.json()

    count_stmt = select(func.count(MovieModel.id)).where(
        MovieModel.year == filter_by_year
    )

    result = await db_session.execute(count_stmt)
    actual_count = result.scalar_one()

    assert actual_count >= 1, "Actual count should be greater than 0"
    assert actual_count == response_data["total_items"], "Count movies mismatch."

    for movie in response_data["movies"]:
        assert (
            movie["year"] == filter_by_year
        ), "Movie year should match the filter year."


@pytest.mark.asyncio
async def test_get_movies_list_with_filter_by_imdb(
    client, db_session, jwt_manager, seed_database, seed_user_groups
):
    """
    Test that verifies filtering movies by imdb.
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

    access_token = jwt_manager.create_access_token({"user_id": user.id})
    filter_by_imdb = movie_record.imdb
    response = await client.get(
        f"/api/v1/cinema/movies/?page=1&per_page=10&imdb={filter_by_imdb}",
        headers={"Authorization": f"Bearer {access_token}"},
    )
    assert (
        response.status_code == 200
    ), f"Expected status code 200, but got {response.status_code}"

    response_data = response.json()

    count_stmt = select(func.count(MovieModel.id)).where(
        MovieModel.imdb >= filter_by_imdb
    )

    result = await db_session.execute(count_stmt)
    actual_count = result.scalar_one()

    assert actual_count >= 1, "Actual count should be greater than 0"
    assert actual_count == response_data["total_items"], "Count movies mismatch."

    for movie in response_data["movies"]:
        assert (
            movie["imdb"] >= filter_by_imdb
        ), "Movie imdb should match the filter imdb."
