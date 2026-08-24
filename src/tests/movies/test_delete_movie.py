from datetime import timedelta

import pytest
from sqlalchemy import select

from src.models import UserGroupModel, UserGroupEnum, UserModel, MovieModel


@pytest.mark.asyncio
async def test_delete_movie_returns_401_when_not_authenticated(client):
    """
    Verify that access is denied when the user is not authenticated.
    """

    response = await client.delete("/api/v1/cinema/movies/10/")

    assert (
        response.status_code == 401
    ), "Expected status code 401 for an unauthenticated user."

    assert (
        response.json()["detail"] == "Not authenticated"
    ), "Unexpected error message for an unauthenticated user."


@pytest.mark.asyncio
async def test_delete_movie_returns_401_for_invalid_access_token(client):
    """
    Verify that users with an invalid access token cannot access the endpoint.
    """
    response = await client.delete(
        "/api/v1/cinema/movies/10/",
        headers={"Authorization": f"Bearer invalid_access_token"},
    )

    assert (
        response.status_code == 401
    ), "Expected status code 401 for an invalid access token."

    assert (
        response.json()["detail"] == "Invalid token."
    ), "Unexpected error message for an invalid token."


@pytest.mark.asyncio
async def test_delete_movie_returns_401_when_authenticated_user_does_not_exist(
    client, jwt_manager
):
    """
    Verify that access is denied when the user does not exist.
    """
    access_token = jwt_manager.create_access_token({"user_id": 17})

    response = await client.delete(
        "/api/v1/cinema/movies/10/",
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert (
        response.status_code == 401
    ), "Expected status code 401 when the user does not exist."

    assert (
        response.json()["detail"] == "User does not exist."
    ), "Unexpected error message for a nonexistent user."


@pytest.mark.asyncio
async def test_delete_movie_returns_401_for_expired_access_token(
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
        "/api/v1/cinema/movies/10/",
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert (
        response.status_code == 401
    ), "Expected status code 401 for token has expired."

    assert (
        response.json()["detail"] == "Token has expired."
    ), "Unexpected error message for token has expired."


@pytest.mark.asyncio
async def test_delete_movie_returns_403_for_authenticated_user(
    client, db_session, jwt_manager, seed_user_groups
):
    """
    Verify that authenticated user cannot access the endpoint.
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
    response = await client.delete(
        "/api/v1/cinema/movies/10/",
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert (
        response.status_code == 403
    ), "Authenticated user should receive 403 Forbidden."


@pytest.mark.asyncio
async def test_delete_movie_returns_204_for_admin_user(
    client, db_session, jwt_manager, seed_user_groups, seed_database
):
    """
    Verify that an admin user can delete a movie.
    """
    stmt = select(UserGroupModel).where(UserGroupModel.name == UserGroupEnum.ADMIN)
    result = await db_session.execute(stmt)
    admin_group = result.scalar_one_or_none()
    assert admin_group is not None, "Default admin group should exist."

    stmt = select(MovieModel).limit(1)
    result = await db_session.execute(stmt)
    movie_record = result.scalar_one_or_none()
    assert movie_record is not None, "Movie should exist in the database."

    admin = UserModel.create(
        email="testadmin@example.com",
        raw_password="StrongPassword123!",
        group_id=admin_group.id,
    )
    admin.is_active = True
    db_session.add(admin)

    await db_session.commit()

    access_token = jwt_manager.create_access_token({"user_id": admin.id})
    movie_record_id = movie_record.id
    url = f"/api/v1/cinema/movies/{movie_record_id}/"
    response = await client.delete(
        url=url,
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert response.status_code == 200, "User should receive 200."

    stmt = select(MovieModel).where(MovieModel.id == movie_record_id)
    result = await db_session.execute(stmt)
    movie_record = result.scalar_one_or_none()

    assert movie_record is None, "Movie record should not exist."
    assert (
        response.json()["message"] == "Movie deleted successfully"
    ), "Expected success message was not returned."


@pytest.mark.asyncio
async def test_delete_movie_returns_204_for_moderator_user(
    client, db_session, jwt_manager, seed_user_groups, seed_database
):
    """
    Verify that a moderator user can delete a movie.
    """
    stmt = select(UserGroupModel).where(UserGroupModel.name == UserGroupEnum.MODERATOR)
    result = await db_session.execute(stmt)
    moderator_group = result.scalar_one_or_none()
    assert moderator_group is not None, "Default moderator group should exist."

    stmt = select(MovieModel).limit(1)
    result = await db_session.execute(stmt)
    movie_record = result.scalar_one_or_none()
    assert movie_record is not None, "Movie should exist in the database."

    moderator = UserModel.create(
        email="testmoderator@example.com",
        raw_password="StrongPassword123!",
        group_id=moderator_group.id,
    )
    moderator.is_active = True

    db_session.add(moderator)
    await db_session.commit()

    access_token = jwt_manager.create_access_token({"user_id": moderator.id})
    movie_record_id = movie_record.id
    url = f"/api/v1/cinema/movies/{movie_record_id}/"
    response = await client.delete(
        url=url,
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert response.status_code == 200, "User should receive 200."

    stmt = select(MovieModel).where(MovieModel.id == movie_record_id)
    result = await db_session.execute(stmt)
    movie_record = result.scalar_one_or_none()

    assert movie_record is None, "Movie record should not exist."
    assert (
        response.json()["message"] == "Movie deleted successfully"
    ), "Expected success message was not returned."


@pytest.mark.asyncio
async def test_delete_movie_returns_404_when_movie_not_found(
    client, db_session, jwt_manager, seed_user_groups
):
    """
    Verify that the user receives a 404 error if a movie with the given id not found.
    """
    stmt = select(UserGroupModel).where(UserGroupModel.name == UserGroupEnum.ADMIN)
    result = await db_session.execute(stmt)
    admin_group = result.scalar_one_or_none()
    assert admin_group is not None, "Default admin group should exist."

    admin = UserModel.create(
        email="testadmin@example.com",
        raw_password="StrongPassword123!",
        group_id=admin_group.id,
    )
    admin.is_active = True
    db_session.add(admin)

    await db_session.commit()

    access_token = jwt_manager.create_access_token({"user_id": admin.id})
    not_exist_movie_id = 10
    url = f"/api/v1/cinema/movies/{not_exist_movie_id}/"
    response = await client.delete(
        url=url,
        headers={"Authorization": f"Bearer {access_token}"},
    )

    response_data = response.json()

    assert response.status_code == 404, "User should receive 404."
    assert response_data["detail"] == "Movie with the given ID was not found."
