from datetime import timedelta
from unittest.mock import patch

import pytest
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError

from src.models import UserGroupModel, UserGroupEnum, UserModel, GenreModel
from src.tests.factories.test_factories import (
    create_movie,
    create_certification,
    create_genre,
)


@pytest.mark.asyncio
async def test_create_genre_returns_401_when_not_authenticated(client):
    """
    Verify that access is denied when the user is not authenticated.
    """

    response = await client.post("/api/v1/cinema/genres/")

    assert (
        response.status_code == 401
    ), "Expected status code 401 for an unauthenticated user."

    assert (
        response.json()["detail"] == "Not authenticated"
    ), "Unexpected error message for an unauthenticated user."


@pytest.mark.asyncio
async def test_create_genre_returns_401_for_invalid_access_token(client):
    """
    Verify that users with an invalid access token cannot access the endpoint.
    """
    response = await client.post(
        "/api/v1/cinema/genres/",
        headers={"Authorization": f"Bearer invalid_access_token"},
    )

    assert (
        response.status_code == 401
    ), "Expected status code 401 for an invalid access token."

    assert (
        response.json()["detail"] == "Invalid token."
    ), "Unexpected error message for an invalid token."


@pytest.mark.asyncio
async def test_create_genre_returns_401_when_authenticated_user_does_not_exist(
    client, jwt_manager
):
    """
    Verify that access is denied when the user does not exist.
    """
    access_token = jwt_manager.create_access_token({"user_id": 17})

    response = await client.post(
        "/api/v1/cinema/genres/",
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert (
        response.status_code == 401
    ), "Expected status code 401 when the user does not exist."

    assert (
        response.json()["detail"] == "User does not exist."
    ), "Unexpected error message for a nonexistent user."


@pytest.mark.asyncio
async def test_create_genre_returns_401_for_expired_access_token(
    client,
    jwt_manager,
):
    """
    Verify that users with an expired access token cannot access the endpoint.
    """
    access_token = jwt_manager.create_access_token(
        {"user_id": 17}, expires_delta=timedelta(days=-1)
    )
    response = await client.post(
        "/api/v1/cinema/genres/",
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert (
        response.status_code == 401
    ), "Expected status code 401 for token has expired."

    assert (
        response.json()["detail"] == "Token has expired."
    ), "Unexpected error message for token has expired."


@pytest.mark.asyncio
async def test_create_genre_returns_403_for_authenticated_user(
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
    response = await client.post(
        "/api/v1/cinema/genres/",
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert (
        response.status_code == 403
    ), "Authenticated user should receive 403 Forbidden."


@pytest.mark.asyncio
async def test_create_genre_returns_201_for_admin_user(
    client, db_session, jwt_manager, seed_user_groups
):
    """
    Verify that an admin user can create a genre.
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
    url = "/api/v1/cinema/genres/"
    payload = {"name": "Action"}
    response = await client.post(
        url=url,
        headers={"Authorization": f"Bearer {access_token}"},
        json=payload,
    )
    response_data = response.json()

    assert response.status_code == 201, "User should receive 201."
    assert (
        response_data["name"] == payload["name"]
    ), "Fields name in response data and payload should match."

    stmt = select(GenreModel).where(GenreModel.name == payload["name"])
    result = await db_session.execute(stmt)
    genre_record = result.scalar_one_or_none()

    assert genre_record is not None, "Genre record should exist."
    assert (
        genre_record.name == payload["name"]
    ), "Fields name in genre record and payload should match."


@pytest.mark.asyncio
async def test_create_genre_returns_201_for_moderator_user(
    client, db_session, jwt_manager, seed_user_groups
):
    """
    Verify that a moderator user can create a genre.
    """
    stmt = select(UserGroupModel).where(UserGroupModel.name == UserGroupEnum.MODERATOR)
    result = await db_session.execute(stmt)
    moderator_group = result.scalar_one_or_none()
    assert moderator_group is not None, "Default moderator group should exist."

    moderator = UserModel.create(
        email="testmoderator@example.com",
        raw_password="StrongPassword123!",
        group_id=moderator_group.id,
    )
    moderator.is_active = True
    db_session.add(moderator)
    await db_session.commit()

    access_token = jwt_manager.create_access_token({"user_id": moderator.id})
    url = "/api/v1/cinema/genres/"
    payload = {"name": "Mikal Jsons"}
    response = await client.post(
        url=url,
        headers={"Authorization": f"Bearer {access_token}"},
        json=payload,
    )
    response_data = response.json()

    assert response.status_code == 201, "User should receive 201."
    assert (
        response_data["name"] == payload["name"]
    ), "Fields name in response data and payload should match."

    stmt = select(GenreModel).where(GenreModel.name == payload["name"])
    result = await db_session.execute(stmt)
    genre_record = result.scalar_one_or_none()

    assert genre_record is not None, "Genre record should exist."
    assert (
        genre_record.name == payload["name"]
    ), "Fields name in genre record and payload should match."


@pytest.mark.asyncio
async def test_create_genre_returns_409_when_genre_exists(
    client, db_session, jwt_manager, seed_user_groups
):
    """
    Verify that the user receives a 409 error if a genre with the given name already exists.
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

    genre_record = GenreModel(name="Action")
    db_session.add(genre_record)

    await db_session.commit()

    access_token = jwt_manager.create_access_token({"user_id": admin.id})
    url = "/api/v1/cinema/genres/"
    payload = {"name": "Action"}
    response = await client.post(
        url=url,
        headers={"Authorization": f"Bearer {access_token}"},
        json=payload,
    )
    response_data = response.json()

    assert response.status_code == 409, "User should receive 409."
    assert response_data["detail"] == "Genre with the received name already exists."


@pytest.mark.asyncio
async def test_create_genre_returns_500_commit_error(
    client, db_session, jwt_manager, seed_user_groups
):
    """
    Validates that the endpoint returns a 500 status code and an appropriate error message
    and the genre is not created in the database.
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
    url = "/api/v1/cinema/genres/"
    payload = {"name": "Action"}

    with patch("routes.movies.AsyncSession.commit", side_effect=SQLAlchemyError):
        response = await client.post(
            url=url, json=payload, headers={"Authorization": f"Bearer {access_token}"}
        )

    stmt = select(GenreModel).where(GenreModel.name == payload["name"])
    result = await db_session.execute(stmt)
    genre_record = result.scalar_one_or_none()

    assert genre_record is None, "Genre record was not created in the database."
    assert (
        response.status_code == 500
    ), "Expected status code 500 for database commit error."
    assert (
        response.json()["detail"] == "An error occurred during genre creation.",
    ), "Unexpected error message for database commit error."


@pytest.mark.asyncio
async def test_update_genre_returns_401_when_not_authenticated(client):
    """
    Verify that access is denied when the user is not authenticated.
    """

    response = await client.patch("/api/v1/cinema/genres/17/")

    assert (
        response.status_code == 401
    ), "Expected status code 401 for an unauthenticated user."

    assert (
        response.json()["detail"] == "Not authenticated"
    ), "Unexpected error message for an unauthenticated user."


@pytest.mark.asyncio
async def test_update_genre_returns_401_for_invalid_access_token(client):
    """
    Verify that users with an invalid access token cannot access the endpoint.
    """
    response = await client.patch(
        "/api/v1/cinema/genres/17/",
        headers={"Authorization": f"Bearer invalid_access_token"},
    )

    assert (
        response.status_code == 401
    ), "Expected status code 401 for an invalid access token."

    assert (
        response.json()["detail"] == "Invalid token."
    ), "Unexpected error message for an invalid token."


@pytest.mark.asyncio
async def test_update_genre_returns_401_when_authenticated_user_does_not_exist(
    client, jwt_manager
):
    """
    Verify that access is denied when the user does not exist.
    """
    access_token = jwt_manager.create_access_token({"user_id": 10})

    response = await client.patch(
        "/api/v1/cinema/genres/17/",
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert (
        response.status_code == 401
    ), "Expected status code 401 when the user does not exist."

    assert (
        response.json()["detail"] == "User does not exist."
    ), "Unexpected error message for a nonexistent user."


#
@pytest.mark.asyncio
async def test_update_genre_returns_401_for_expired_access_token(
    client,
    jwt_manager,
):
    """
    Verify that users with an expired access token cannot access the endpoint.
    """
    access_token = jwt_manager.create_access_token(
        {"user_id": 10}, expires_delta=timedelta(days=-1)
    )
    response = await client.patch(
        "/api/v1/cinema/genres/17/",
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert (
        response.status_code == 401
    ), "Expected status code 401 for token has expired."

    assert (
        response.json()["detail"] == "Token has expired."
    ), "Unexpected error message for token has expired."


@pytest.mark.asyncio
async def test_update_genre_returns_403_for_authenticated_user(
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
    response = await client.patch(
        "/api/v1/cinema/genres/10/",
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert (
        response.status_code == 403
    ), "Authenticated user should receive 403 Forbidden."


@pytest.mark.asyncio
async def test_update_genre_returns_200_for_admin_user(
    client, db_session, jwt_manager, seed_user_groups
):
    """
    Verify that an admin user can update a genre.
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

    genre = GenreModel(name="Action")
    db_session.add(genre)

    await db_session.commit()

    access_token = jwt_manager.create_access_token({"user_id": admin.id})
    genre_id = genre.id
    url = f"/api/v1/cinema/genres/{genre_id}/"
    payload = {"name": "Comedy"}
    response = await client.patch(
        url=url,
        headers={"Authorization": f"Bearer {access_token}"},
        json=payload,
    )
    response_data = response.json()

    assert response.status_code == 200, "User should receive 200."
    assert (
        response_data["name"] == payload["name"]
    ), "Fields name in response data and payload should match."

    db_session.expire_all()

    stmt = select(GenreModel).where(GenreModel.id == genre_id)
    result = await db_session.execute(stmt)
    genre_record = result.scalar_one_or_none()

    assert genre_record is not None, "Genre record should exist."
    assert (
        genre_record.name == payload["name"]
    ), "Fields name in genre record and payload should match."


@pytest.mark.asyncio
async def test_update_genre_returns_200_for_moderator_user(
    client, db_session, jwt_manager, seed_user_groups
):
    """
    Verify that a moderator user can update a genre.
    """
    stmt = select(UserGroupModel).where(UserGroupModel.name == UserGroupEnum.MODERATOR)
    result = await db_session.execute(stmt)
    moderator_group = result.scalar_one_or_none()
    assert moderator_group is not None, "Default moderator group should exist."

    moderator = UserModel.create(
        email="testmoderator@example.com",
        raw_password="StrongPassword123!",
        group_id=moderator_group.id,
    )
    moderator.is_active = True
    db_session.add(moderator)

    genre = GenreModel(name="Action")
    db_session.add(genre)

    await db_session.commit()

    access_token = jwt_manager.create_access_token({"user_id": moderator.id})
    genre_id = genre.id
    url = f"/api/v1/cinema/genres/{genre_id}/"
    payload = {"name": "Comedy"}
    response = await client.patch(
        url=url,
        headers={"Authorization": f"Bearer {access_token}"},
        json=payload,
    )
    response_data = response.json()

    assert response.status_code == 200, "User should receive 200."
    assert (
        response_data["name"] == payload["name"]
    ), "Fields name in response data and payload should match."

    db_session.expire_all()

    stmt = select(GenreModel).where(GenreModel.id == genre_id)
    result = await db_session.execute(stmt)
    genre_record = result.scalar_one_or_none()

    assert genre_record is not None, "Genre record should exist."
    assert (
        genre_record.name == payload["name"]
    ), "Fields name in genre record and payload should match."


@pytest.mark.asyncio
async def test_update_genre_returns_404_received_id_not_found(
    client, db_session, jwt_manager, seed_user_groups
):
    """
    Verify if a genre with the received ID not found, an HTTP 404 error is returned.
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
    not_exist_genre_id = 10
    url = f"/api/v1/cinema/genres/{not_exist_genre_id}/"
    payload = {"name": "Action"}
    response = await client.patch(
        url=url,
        headers={"Authorization": f"Bearer {access_token}"},
        json=payload,
    )

    assert response.status_code == 404, "Expected status code 404"

    assert (
        response.json()["detail"] == "Genre with the received ID not found."
    ), "Unexpected error message."


@pytest.mark.asyncio
async def test_update_genre_returns_409_received_name_already_exist(
    client, db_session, jwt_manager, seed_user_groups
):
    """
    Verify that updating a genre with an existing name returns HTTP 409 Conflict.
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

    genre_1 = GenreModel(name="Action")
    genre_2 = GenreModel(name="Comedy")

    db_session.add_all((admin, genre_1, genre_2))

    await db_session.commit()

    access_token = jwt_manager.create_access_token({"user_id": admin.id})
    genre_1_id = genre_1.id
    url = f"/api/v1/cinema/genres/{genre_1_id}/"
    payload = {"name": "Comedy"}
    response = await client.patch(
        url=url,
        headers={"Authorization": f"Bearer {access_token}"},
        json=payload,
    )

    assert response.status_code == 409, "Expected status code 409"

    assert (
        response.json()["detail"] == "Genre with the received name already exists."
    ), "Unexpected error message."

    stmt = select(GenreModel).where(GenreModel.id == genre_1_id)
    result = await db_session.execute(stmt)
    updated_genre = result.scalar_one_or_none()

    assert updated_genre is not None, "Genre should exist."
    assert (updated_genre.name == "Action",), "Updated gener name should be Action."


@pytest.mark.asyncio
async def test_update_genre_returns_500_commit_error(
    client, db_session, jwt_manager, seed_user_groups
):
    """
    Validates that the endpoint returns a 500 status code and an appropriate error message
    and the genre is not created in the database.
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

    genre_before = GenreModel(name="Action")

    db_session.add_all((admin, genre_before))
    await db_session.commit()

    access_token = jwt_manager.create_access_token({"user_id": admin.id})
    genre_id = genre_before.id
    url = f"/api/v1/cinema/genres/{genre_id}/"
    payload = {"name": "Comedy"}

    with patch("routes.movies.AsyncSession.commit", side_effect=SQLAlchemyError):
        response = await client.patch(
            url=url, json=payload, headers={"Authorization": f"Bearer {access_token}"}
        )

    stmt = select(GenreModel).where(GenreModel.id == genre_id)
    result = await db_session.execute(stmt)
    genre_after = result.scalar_one_or_none()

    assert genre_after is not None, "Genre record should exist in the database."
    assert (
        genre_after.name == genre_before.name
    ), "Genre name after and before update should be the same."
    assert (
        response.status_code == 500
    ), "Expected status code 500 for database commit error."
    assert (
        response.json()["detail"] == "An error occurred during genre updating.",
    ), "Unexpected error message for database commit error."


@pytest.mark.asyncio
async def test_delete_genre_returns_401_when_not_authenticated(client):
    """
    Verify that access is denied when the user is not authenticated.
    """

    response = await client.delete("/api/v1/cinema/genres/10/")

    assert (
        response.status_code == 401
    ), "Expected status code 401 for an unauthenticated user."

    assert (
        response.json()["detail"] == "Not authenticated"
    ), "Unexpected error message for an unauthenticated user."


@pytest.mark.asyncio
async def test_delete_genre_returns_401_for_invalid_access_token(client):
    """
    Verify that users with an invalid access token cannot access the endpoint.
    """
    response = await client.delete(
        "/api/v1/cinema/genres/10/",
        headers={"Authorization": f"Bearer invalid_access_token"},
    )

    assert (
        response.status_code == 401
    ), "Expected status code 401 for an invalid access token."

    assert (
        response.json()["detail"] == "Invalid token."
    ), "Unexpected error message for an invalid token."


@pytest.mark.asyncio
async def test_delete_genre_returns_401_when_authenticated_user_does_not_exist(
    client, jwt_manager
):
    """
    Verify that access is denied when the user does not exist.
    """
    access_token = jwt_manager.create_access_token({"user_id": 17})

    response = await client.delete(
        "/api/v1/cinema/genres/10/",
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert (
        response.status_code == 401
    ), "Expected status code 401 when the user does not exist."

    assert (
        response.json()["detail"] == "User does not exist."
    ), "Unexpected error message for a nonexistent user."


@pytest.mark.asyncio
async def test_delete_genre_returns_401_for_expired_access_token(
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
        "/api/v1/cinema/genres/10/",
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert (
        response.status_code == 401
    ), "Expected status code 401 for token has expired."

    assert (
        response.json()["detail"] == "Token has expired."
    ), "Unexpected error message for token has expired."


@pytest.mark.asyncio
async def test_delete_genre_returns_403_for_authenticated_user(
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
        "/api/v1/cinema/genres/10/",
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert (
        response.status_code == 403
    ), "Authenticated user should receive 403 Forbidden."


@pytest.mark.asyncio
async def test_delete_genre_returns_204_for_admin_user(
    client, db_session, jwt_manager, seed_user_groups
):
    """
    Verify that an admin user can delete a genre.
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

    genre = GenreModel(name="Action")
    db_session.add(genre)

    await db_session.commit()

    access_token = jwt_manager.create_access_token({"user_id": admin.id})
    genre_id = genre.id
    url = f"/api/v1/cinema/genres/{genre_id}/"
    response = await client.delete(
        url=url,
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert response.status_code == 204, "User should receive 204."

    stmt = select(GenreModel).where(GenreModel.id == genre_id)
    result = await db_session.execute(stmt)
    genre_record = result.scalar_one_or_none()

    assert genre_record is None, "Genre record should not exist."
    assert response.content == b"", "Response body should be empty."


@pytest.mark.asyncio
async def test_delete_genre_returns_204_for_moderator_user(
    client, db_session, jwt_manager, seed_user_groups
):
    """
    Verify that a moderator user can delete a genre.
    """
    stmt = select(UserGroupModel).where(UserGroupModel.name == UserGroupEnum.MODERATOR)
    result = await db_session.execute(stmt)
    moderator_group = result.scalar_one_or_none()
    assert moderator_group is not None, "Default moderator group should exist."

    moderator = UserModel.create(
        email="testmoderator@example.com",
        raw_password="StrongPassword123!",
        group_id=moderator_group.id,
    )
    moderator.is_active = True
    db_session.add(moderator)

    genre = GenreModel(name="Action")
    db_session.add(genre)

    await db_session.commit()

    access_token = jwt_manager.create_access_token({"user_id": moderator.id})
    genre_id = genre.id
    url = f"/api/v1/cinema/genres/{genre_id}/"
    response = await client.delete(
        url=url,
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert response.status_code == 204, "User should receive 204."

    stmt = select(GenreModel).where(GenreModel.id == genre_id)
    result = await db_session.execute(stmt)
    genre_record = result.scalar_one_or_none()

    assert genre_record is None, "Genre record should not exist."
    assert response.content == b"", "Response body should be empty."


@pytest.mark.asyncio
async def test_delete_genre_returns_404_when_genre_not_found(
    client, db_session, jwt_manager, seed_user_groups
):
    """
    Verify that the user receives a 404 error if a genre with the given id not found.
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
    not_exist_genre_id = 10
    url = f"/api/v1/cinema/genres/{not_exist_genre_id}/"
    response = await client.delete(
        url=url,
        headers={"Authorization": f"Bearer {access_token}"},
    )

    response_data = response.json()

    assert response.status_code == 404, "User should receive 404."
    assert response_data["detail"] == "Genre with the given ID was not found."


@pytest.mark.asyncio
async def test_list_genres_returns_401_when_not_authenticated(client):
    """
    Verify that access is denied when the user is not authenticated.
    """

    response = await client.get("/api/v1/cinema/genres/")

    assert (
        response.status_code == 401
    ), "Expected status code 401 for an unauthenticated user."

    assert (
        response.json()["detail"] == "Not authenticated"
    ), "Unexpected error message for an unauthenticated user."


@pytest.mark.asyncio
async def test_list_genres_returns_401_for_invalid_access_token(client):
    """
    Verify that users with an invalid access token cannot access the endpoint.
    """
    response = await client.get(
        "/api/v1/cinema/genres/",
        headers={"Authorization": f"Bearer invalid_access_token"},
    )

    assert (
        response.status_code == 401
    ), "Expected status code 401 for an invalid access token."

    assert (
        response.json()["detail"] == "Invalid token."
    ), "Unexpected error message for an invalid token."


@pytest.mark.asyncio
async def test_list_genres_returns_401_when_authenticated_user_does_not_exist(
    client, jwt_manager
):
    """
    Verify that access is denied when the user does not exist.
    """
    access_token = jwt_manager.create_access_token({"user_id": 17})

    response = await client.get(
        "/api/v1/cinema/genres/",
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert (
        response.status_code == 401
    ), "Expected status code 401 when the user does not exist."

    assert (
        response.json()["detail"] == "User does not exist."
    ), "Unexpected error message for a nonexistent user."


@pytest.mark.asyncio
async def test_list_genres_returns_401_for_expired_access_token(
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
        "/api/v1/cinema/genres/",
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert (
        response.status_code == 401
    ), "Expected status code 401 for token has expired."

    assert (
        response.json()["detail"] == "Token has expired."
    ), "Unexpected error message for token has expired."


@pytest.mark.asyncio
async def test_list_genres_returns_200_list_genres_for_authenticated_user(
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
    genre_1 = create_genre(name="Genre_1")
    genre_2 = create_genre(name="Genre_2")

    db_session.add_all((certificate, genre_1, genre_2))
    await db_session.flush()

    movie_1 = create_movie(name="Test_movie_1", certification_id=certificate.id)
    movie_1.genres.append(genre_1)

    movie_2 = create_movie(name="Test_movie_2", certification_id=certificate.id)
    movie_2.genres.append(genre_1)

    db_session.add_all((movie_1, movie_2))

    await db_session.commit()

    access_token = jwt_manager.create_access_token({"user_id": user.id})
    response = await client.get(
        "/api/v1/cinema/genres/",
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert response.status_code == 200, "Authenticated user should receive 200"
    response_data = response.json()
    assert len(response_data["genres"]) == 2, "Response data should contain two genres."

    genres = {genre["name"]: genre for genre in response_data["genres"]}
    assert genre_1.name in genres, "Genre_1 should exist in genres."
    assert genre_2.name in genres, "Genre_2 should exist in genres."

    assert genres[genre_1.name]["movies_count"] == 2
    assert genres[genre_2.name]["movies_count"] == 0


@pytest.mark.asyncio
async def test_get_genres_by_id_returns_401_when_not_authenticated(client):
    """
    Verify that access is denied when the user is not authenticated.
    """

    response = await client.get("/api/v1/cinema/genres/10/")

    assert (
        response.status_code == 401
    ), "Expected status code 401 for an unauthenticated user."

    assert (
        response.json()["detail"] == "Not authenticated"
    ), "Unexpected error message for an unauthenticated user."


@pytest.mark.asyncio
async def test_get_genre_by_id_returns_401_for_invalid_access_token(client):
    """
    Verify that users with an invalid access token cannot access the endpoint.
    """
    response = await client.get(
        "/api/v1/cinema/genres/10/",
        headers={"Authorization": f"Bearer invalid_access_token"},
    )

    assert (
        response.status_code == 401
    ), "Expected status code 401 for an invalid access token."

    assert (
        response.json()["detail"] == "Invalid token."
    ), "Unexpected error message for an invalid token."


@pytest.mark.asyncio
async def test_get_genre_by_id_returns_401_when_authenticated_user_does_not_exist(
    client, jwt_manager
):
    """
    Verify that access is denied when the user does not exist.
    """
    access_token = jwt_manager.create_access_token({"user_id": 17})

    response = await client.get(
        "/api/v1/cinema/genres/10/",
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert (
        response.status_code == 401
    ), "Expected status code 401 when the user does not exist."

    assert (
        response.json()["detail"] == "User does not exist."
    ), "Unexpected error message for a nonexistent user."


@pytest.mark.asyncio
async def test_get_genre_by_id_returns_401_for_expired_access_token(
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
        "/api/v1/cinema/genres/10/",
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert (
        response.status_code == 401
    ), "Expected status code 401 for token has expired."

    assert (
        response.json()["detail"] == "Token has expired."
    ), "Unexpected error message for token has expired."


@pytest.mark.asyncio
async def test_get_genre_by_id_returns_200_genre_details_for_authenticated_user(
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
    genre_1 = create_genre(name="Genre_1")
    genre_2 = create_genre(name="Genre_2")

    db_session.add_all((certificate, genre_1, genre_2))
    await db_session.flush()

    movie_1 = create_movie(name="Test_movie_1", certification_id=certificate.id)
    movie_1.genres.append(genre_1)
    movie_1.genres.append(genre_2)

    movie_2 = create_movie(name="Test_movie_2", certification_id=certificate.id)
    movie_2.genres.append(genre_1)

    db_session.add_all((movie_1, movie_2))

    await db_session.commit()

    access_token = jwt_manager.create_access_token({"user_id": user.id})
    genre_id = genre_1.id
    response = await client.get(
        f"/api/v1/cinema/genres/{genre_id}/",
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert response.status_code == 200, "Authenticated user should receive 200"
    response_data = response.json()
    assert len(response_data["movies"]) == 2, "Response data should contain two movies."
    assert response_data["genre_id"] == genre_1.id, "Genre id should match."
    assert response_data["genre_name"] == genre_1.name, "Genre name should match."
    movie_names = {movie["name"] for movie in response_data["movies"]}

    assert movie_names == {
        "Test_movie_1",
        "Test_movie_2",
    }, "Movie names should match."


@pytest.mark.asyncio
async def test_get_genre_by_id_returns_404_genre_not_found(
    client, db_session, jwt_manager, seed_user_groups
):
    """
    Verify that the user receives a 404 error if a genre with the given id not found.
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
    not_exist_genre_id = 20
    response = await client.get(
        f"/api/v1/cinema/genres/{not_exist_genre_id}/",
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert response.status_code == 404, "Authenticated user should receive 404"
    assert response.json()["detail"] == "Genre with the given ID was not found."
