import pytest
from sqlalchemy import select, func
from sqlalchemy.orm import selectinload

from src.models import (
    UserGroupModel,
    UserGroupEnum,
    MovieModel,
    UserModel,
    StarModel,
    DirectorModel,
)


@pytest.mark.asyncio
async def test_get_movies_list_with_search_by_name(
    client, db_session, jwt_manager, seed_database, seed_user_groups
):
    """
    Test that verifies searching movies by name.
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
    search_movie_name = movie_record.name
    response = await client.get(
        f"/api/v1/cinema/movies/?page=1&per_page=10&name={search_movie_name}",
        headers={"Authorization": f"Bearer {access_token}"},
    )
    assert (
        response.status_code == 200
    ), f"Expected status code 200, but got {response.status_code}"

    response_data = response.json()

    count_stmt = select(func.count(MovieModel.id)).where(
        MovieModel.name.ilike(f"%{movie_record.name}%")
    )
    result = await db_session.execute(count_stmt)
    actual_count = result.scalar_one()

    assert actual_count >= 1, "Actual count should be greater than 0"
    assert actual_count == response_data["total_items"], "Count movies mismatch."

    for movie in response_data["movies"]:
        assert (
            search_movie_name.lower() in movie["name"].lower()
        ), "Movie name should be contained in the response movie name."


@pytest.mark.asyncio
async def test_get_movies_list_with_search_by_description(
    client, db_session, jwt_manager, seed_database, seed_user_groups
):
    """
    Test that verifies searching movies by description.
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
    search_movie_description = movie_record.description
    response = await client.get(
        f"/api/v1/cinema/movies/?page=1&per_page=10&description={search_movie_description}",
        headers={"Authorization": f"Bearer {access_token}"},
    )
    assert (
        response.status_code == 200
    ), f"Expected status code 200, but got {response.status_code}"

    response_data = response.json()

    count_stmt = select(func.count(MovieModel.id)).where(
        MovieModel.description.ilike(f"%{movie_record.description}%")
    )
    result = await db_session.execute(count_stmt)
    actual_count = result.scalar_one()

    assert actual_count >= 1, "Actual count should be greater than 0"
    assert actual_count == response_data["total_items"], "Count movies mismatch."

    for movie in response_data["movies"]:
        assert (
            search_movie_description.lower() in movie["description"].lower()
        ), "Movie description should be contained in the response movie description."


@pytest.mark.asyncio
async def test_get_movies_list_with_search_by_actor(
    client, db_session, jwt_manager, seed_database, seed_user_groups
):
    """
    Test that verifies searching movies by actor.
    """
    stmt = select(UserGroupModel).where(UserGroupModel.name == UserGroupEnum.USER)
    result = await db_session.execute(stmt)
    user_group = result.scalar_one_or_none()
    assert user_group is not None, "Default user group should exist."

    stmt = select(MovieModel).options(selectinload(MovieModel.stars)).limit(1)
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
    search_actor_name = movie_record.stars[0].name
    response = await client.get(
        f"/api/v1/cinema/movies/?page=1&per_page=10&actor={search_actor_name}",
        headers={"Authorization": f"Bearer {access_token}"},
    )
    assert (
        response.status_code == 200
    ), f"Expected status code 200, but got {response.status_code}"

    response_data = response.json()

    count_stmt = select(func.count(MovieModel.id)).where(
        MovieModel.stars.any(StarModel.name.ilike(f"%{search_actor_name}%"))
    )
    result = await db_session.execute(count_stmt)
    actual_count = result.scalar_one()

    assert actual_count >= 1, "Actual count should be greater than 0"
    assert actual_count == response_data["total_items"], "Count movies mismatch."

    for movie in response_data["movies"]:
        movie_actors = [star["name"].lower() for star in movie["stars"]]
        assert (
            search_actor_name.lower() in movie_actors
        ), "Response movie actor(s) do not contain the searching actor."


@pytest.mark.asyncio
async def test_get_movies_list_with_search_by_director(
    client, db_session, jwt_manager, seed_database, seed_user_groups
):
    """
    Test that verifies searching movies by director.
    """
    stmt = select(UserGroupModel).where(UserGroupModel.name == UserGroupEnum.USER)
    result = await db_session.execute(stmt)
    user_group = result.scalar_one_or_none()
    assert user_group is not None, "Default user group should exist."

    stmt = select(MovieModel).options(selectinload(MovieModel.directors)).limit(1)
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
    search_director_name = movie_record.directors[0].name
    response = await client.get(
        f"/api/v1/cinema/movies/?page=1&per_page=10&director={search_director_name}",
        headers={"Authorization": f"Bearer {access_token}"},
    )
    assert (
        response.status_code == 200
    ), f"Expected status code 200, but got {response.status_code}"

    response_data = response.json()

    count_stmt = select(func.count(MovieModel.id)).where(
        MovieModel.directors.any(DirectorModel.name.ilike(f"%{search_director_name}%"))
    )
    result = await db_session.execute(count_stmt)
    actual_count = result.scalar_one()

    assert actual_count >= 1, "Actual count should be greater than 0"
    assert actual_count == response_data["total_items"], "Count movies mismatch."

    for movie in response_data["movies"]:
        movie_directors = [director["name"].lower() for director in movie["directors"]]
        assert (
            search_director_name.lower() in movie_directors
        ), "Response movie director(s) do not contain the searching director."
