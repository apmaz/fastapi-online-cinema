import pytest
from sqlalchemy import select, func
from sqlalchemy.orm import joinedload

from src.models import (
    UserGroupModel,
    UserGroupEnum,
    MovieModel,
    UserModel,
    StarModel,
    DirectorModel,
    FavoriteMovieModel
)


@pytest.mark.asyncio
async def test_get_favorite_movies_list_with_search_by_name(
    client, db_session, jwt_manager, seed_database, seed_user_groups
):
    """
    Test that verifies searching favorite movies by name.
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
    search_movie_name = favorite_movie.name
    response = await client.get(
        f"/api/v1/cinema/me/favorites/?page=1&per_page=10&name={search_movie_name}",
        headers={"Authorization": f"Bearer {access_token}"},
    )
    assert (
        response.status_code == 200
    ), f"Expected status code 200, but got {response.status_code}"

    response_data = response.json()

    count_stmt = (select(func.count(MovieModel.id))
                  .join(MovieModel.favorite_movies)
                  .where(FavoriteMovieModel.user_id == user.id, MovieModel.name.ilike(f"%{search_movie_name}%")
    ))
    result = await db_session.execute(count_stmt)
    actual_count = result.scalar_one()

    assert actual_count >= 1, "Actual count should be greater than 0"
    assert actual_count == response_data["total_items"], "Count movies mismatch."

    for movie in response_data["favorites"]:
        assert (
            search_movie_name.lower() in movie["name"].lower()
        ), "Movie name should be contained in the response movie name."


@pytest.mark.asyncio
async def test_get_favorite_movies_list_with_search_by_description(
    client, db_session, jwt_manager, seed_database, seed_user_groups
):
    """
    Test that verifies searching favorites movies by description.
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
    search_movie_description = favorite_movie.description
    response = await client.get(
        f"/api/v1/cinema/me/favorites/?page=1&per_page=10&description={search_movie_description}",
        headers={"Authorization": f"Bearer {access_token}"},
    )
    assert (
        response.status_code == 200
    ), f"Expected status code 200, but got {response.status_code}"

    response_data = response.json()

    count_stmt = (
        select(func.count(MovieModel.id))
        .join(MovieModel.favorite_movies)
        .where(
            FavoriteMovieModel.user_id == user.id,
            MovieModel.description.ilike(f"%{favorite_movie.description}%"),
        )
    )
    result = await db_session.execute(count_stmt)
    actual_count = result.scalar_one()

    assert actual_count >= 1, "Actual count should be greater than 0"
    assert actual_count == response_data["total_items"], "Count movies mismatch."

    for movie in response_data["favorites"]:
        assert (
            search_movie_description.lower() in movie["description"].lower()
        ), "Movie description should be contained in the response movie description."


@pytest.mark.asyncio
async def test_get_favorite_movies_list_with_search_by_actor(
    client, db_session, jwt_manager, seed_database, seed_user_groups
):
    """
    Test that verifies searching favorite movies by actor.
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
        .join(MovieModel.favorite_movies).options(joinedload(MovieModel.stars))
        .where(FavoriteMovieModel.user_id == user.id)
        .limit(1)
    )
    result = await db_session.execute(stmt)
    favorite_movie = result.scalars().first()
    assert favorite_movie is not None, "Movie should exist in the database."

    access_token = jwt_manager.create_access_token({"user_id": user.id})
    search_actor_name = favorite_movie.stars[0].name
    response = await client.get(
        f"/api/v1/cinema/me/favorites/?page=1&per_page=10&actor={search_actor_name}",
        headers={"Authorization": f"Bearer {access_token}"},
    )
    assert (
        response.status_code == 200
    ), f"Expected status code 200, but got {response.status_code}"

    response_data = response.json()

    count_stmt = (
        select(func.count(MovieModel.id))
        .join(MovieModel.favorite_movies)
        .where(
            FavoriteMovieModel.user_id == user.id,
            MovieModel.stars.any(StarModel.name.ilike(f"%{search_actor_name}%")),
        )
    )
    result = await db_session.execute(count_stmt)
    actual_count = result.scalar_one()


    assert actual_count >= 1, "Actual count should be greater than 0"
    assert actual_count == response_data["total_items"], "Count movies mismatch."

    for movie in response_data["favorites"]:
        movie_actors = [star["name"].lower() for star in movie["stars"]]
        assert (
            search_actor_name.lower() in movie_actors
        ), "Response movie actor(s) do not contain the searching actor."


@pytest.mark.asyncio
async def test_get_favorite_movies_list_with_search_by_director(
    client, db_session, jwt_manager, seed_database, seed_user_groups
):
    """
    Test that verifies searching favorite movies by director.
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
        .options(joinedload(MovieModel.directors))
        .where(FavoriteMovieModel.user_id == user.id)
        .limit(1)
    )
    result = await db_session.execute(stmt)
    favorite_movie = result.scalars().first()
    assert favorite_movie is not None, "Movie should exist in the database."

    access_token = jwt_manager.create_access_token({"user_id": user.id})
    search_director_name = favorite_movie.directors[0].name
    response = await client.get(
        f"/api/v1/cinema/me/favorites/?page=1&per_page=10&director={search_director_name}",
        headers={"Authorization": f"Bearer {access_token}"},
    )
    assert (
        response.status_code == 200
    ), f"Expected status code 200, but got {response.status_code}"

    response_data = response.json()

    count_stmt = (
        select(func.count(MovieModel.id))
        .join(MovieModel.favorite_movies)
        .where(
            FavoriteMovieModel.user_id == user.id,
            MovieModel.directors.any(DirectorModel.name.ilike(f"%{search_director_name}%")),
        )
    )
    result = await db_session.execute(count_stmt)
    actual_count = result.scalar_one()

    assert actual_count >= 1, "Actual count should be greater than 0"
    assert actual_count == response_data["total_items"], "Count movies mismatch."

    for movie in response_data["favorites"]:
        movie_directors = [director["name"].lower() for director in movie["directors"]]
        assert (
            search_director_name.lower() in movie_directors
        ), "Response movie director(s) do not contain the searching director."
