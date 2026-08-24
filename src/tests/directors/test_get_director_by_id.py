from datetime import timedelta

import pytest
from sqlalchemy import select

from src.models import UserGroupModel, UserGroupEnum, UserModel
from src.tests.factories.test_factories import (
    create_movie,
    create_certification,
    create_director,
)


@pytest.mark.asyncio
async def test_get_director_by_id_returns_401_when_not_authenticated(client):
    """
    Verify that access is denied when the user is not authenticated.
    """

    response = await client.get("/api/v1/cinema/directors/10/")

    assert (
        response.status_code == 401
    ), "Expected status code 401 for an unauthenticated user."

    assert (
        response.json()["detail"] == "Not authenticated"
    ), "Unexpected error message for an unauthenticated user."


@pytest.mark.asyncio
async def test_get_director_by_id_returns_401_for_invalid_access_token(client):
    """
    Verify that users with an invalid access token cannot access the endpoint.
    """
    response = await client.get(
        "/api/v1/cinema/directors/10/",
        headers={"Authorization": f"Bearer invalid_access_token"},
    )

    assert (
        response.status_code == 401
    ), "Expected status code 401 for an invalid access token."

    assert (
        response.json()["detail"] == "Invalid token."
    ), "Unexpected error message for an invalid token."


@pytest.mark.asyncio
async def test_get_director_by_id_returns_401_when_authenticated_user_does_not_exist(
    client, jwt_manager
):
    """
    Verify that access is denied when the user does not exist.
    """
    access_token = jwt_manager.create_access_token({"user_id": 17})

    response = await client.get(
        "/api/v1/cinema/directors/10/",
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert (
        response.status_code == 401
    ), "Expected status code 401 when the user does not exist."

    assert (
        response.json()["detail"] == "User does not exist."
    ), "Unexpected error message for a nonexistent user."


@pytest.mark.asyncio
async def test_get_director_by_id_returns_401_for_expired_access_token(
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
        "/api/v1/cinema/directors/10/",
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert (
        response.status_code == 401
    ), "Expected status code 401 for token has expired."

    assert (
        response.json()["detail"] == "Token has expired."
    ), "Unexpected error message for token has expired."


@pytest.mark.asyncio
async def test_get_director_by_id_returns_200_director_details_for_authenticated_user(
    client, db_session, jwt_manager, seed_user_groups
):
    """
    Verify that authenticated user can access the endpoint.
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

    certificate = create_certification()
    director_1 = create_director(name="Director_1")
    director_2 = create_director(name="Director_2")

    db_session.add_all((certificate, director_1, director_2))
    await db_session.flush()

    movie_1 = create_movie(name="Test_movie_1", certification_id=certificate.id)
    movie_1.directors.append(director_1)
    movie_1.directors.append(director_2)

    movie_2 = create_movie(name="Test_movie_2", certification_id=certificate.id)
    movie_2.directors.append(director_1)

    db_session.add_all((movie_1, movie_2))

    await db_session.commit()

    access_token = jwt_manager.create_access_token({"user_id": user.id})
    director_id = director_1.id
    response = await client.get(
        f"/api/v1/cinema/directors/{director_id}/",
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert response.status_code == 200, "Authenticated user should receive 200"
    response_data = response.json()
    assert len(response_data["movies"]) == 2, "Response data should contain two movies."
    assert response_data["director_id"] == director_1.id, "Director id should match."
    assert (
        response_data["director_name"] == director_1.name
    ), "Director name should match."
    movie_names = {movie["name"] for movie in response_data["movies"]}

    assert movie_names == {
        "Test_movie_1",
        "Test_movie_2",
    }, "Movie names should match."


@pytest.mark.asyncio
async def test_get_director_by_id_returns_404_director_not_found(
    client, db_session, jwt_manager, seed_user_groups
):
    """
    Verify that the user receives a 404 error if a director with the given id not found.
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
    not_exist_director_id = 20
    response = await client.get(
        f"/api/v1/cinema/directors/{not_exist_director_id}/",
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert response.status_code == 404, "Authenticated user should receive 404"
    assert response.json()["detail"] == "Director with the given ID was not found."
