from datetime import timedelta
from unittest.mock import patch

import pytest
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError

from src.models import UserGroupModel, UserGroupEnum, UserModel, StarModel


@pytest.mark.asyncio
async def test_update_star_returns_401_for_invalid_access_token(client):
    """
    Verify that users with an invalid access token cannot access the endpoint.
    """
    response = await client.patch(
        "/api/v1/cinema/stars/17/",
        headers={"Authorization": f"Bearer invalid_access_token"},
    )

    assert (
        response.status_code == 401
    ), "Expected status code 401 for an invalid access token."

    assert (
        response.json()["detail"] == "Invalid token."
    ), "Unexpected error message for an invalid token."


@pytest.mark.asyncio
async def test_update_star_returns_401_when_authenticated_user_does_not_exist(
    client, jwt_manager
):
    """
    Verify that access is denied when the user does not exist.
    """
    access_token = jwt_manager.create_access_token({"user_id": 10})

    response = await client.patch(
        "/api/v1/cinema/stars/17/",
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert (
        response.status_code == 401
    ), "Expected status code 401 when the user does not exist."

    assert (
        response.json()["detail"] == "User does not exist."
    ), "Unexpected error message for a nonexistent user."


@pytest.mark.asyncio
async def test_update_star_returns_401_for_expired_access_token(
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
        "/api/v1/cinema/stars/17/",
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert (
        response.status_code == 401
    ), "Expected status code 401 for token has expired."

    assert (
        response.json()["detail"] == "Token has expired."
    ), "Unexpected error message for token has expired."


@pytest.mark.asyncio
async def test_update_star_returns_403_for_authenticated_user(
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
        "/api/v1/cinema/stars/10/",
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert (
        response.status_code == 403
    ), "Authenticated user should receive 403 Forbidden."


@pytest.mark.asyncio
async def test_update_star_returns_200_for_admin_user(
    client, db_session, jwt_manager, seed_user_groups
):
    """
    Verify that an admin user can update a star.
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

    star = StarModel(name="Bread Pit")
    db_session.add(star)

    await db_session.commit()

    access_token = jwt_manager.create_access_token({"user_id": admin.id})
    star_id = star.id
    url = f"/api/v1/cinema/stars/{star_id}/"
    payload = {"name": "Mikel Json"}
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

    stmt = select(StarModel).where(StarModel.id == star_id)
    result = await db_session.execute(stmt)
    star_record = result.scalar_one_or_none()

    assert star_record is not None, "Star record should exist."
    assert (
        star_record.name == payload["name"]
    ), "Fields name in star record and payload should match."


@pytest.mark.asyncio
async def test_update_star_returns_200_for_moderator_user(
    client, db_session, jwt_manager, seed_user_groups
):
    """
    Verify that a moderator user can update a star.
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

    star = StarModel(name="Bread Pit")
    db_session.add(star)

    await db_session.commit()

    access_token = jwt_manager.create_access_token({"user_id": moderator.id})
    star_id = star.id
    url = f"/api/v1/cinema/stars/{star_id}/"
    payload = {"name": "Mikel Json"}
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

    stmt = select(StarModel).where(StarModel.id == star_id)
    result = await db_session.execute(stmt)
    star_record = result.scalar_one_or_none()

    assert star_record is not None, "Star record should exist."
    assert (
        star_record.name == payload["name"]
    ), "Fields name in star record and payload should match."


@pytest.mark.asyncio
async def test_update_star_returns_404_received_id_not_found(
    client, db_session, jwt_manager, seed_user_groups
):
    """
    Verify if a star with the received ID not found, an HTTP 404 error is returned.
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
    not_exist_star_id = 10
    url = f"/api/v1/cinema/stars/{not_exist_star_id}/"
    payload = {"name": "Bread Pit"}
    response = await client.patch(
        url=url,
        headers={"Authorization": f"Bearer {access_token}"},
        json=payload,
    )

    assert response.status_code == 404, "Expected status code 404"

    assert (
        response.json()["detail"] == "Star with the received ID not found."
    ), "Unexpected error message."


@pytest.mark.asyncio
async def test_update_star_returns_409_received_name_already_exist(
    client, db_session, jwt_manager, seed_user_groups
):
    """
    Verify that updating a star with an existing name returns HTTP 409 Conflict.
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

    star_1 = StarModel(name="Bread Pit")
    star_2 = StarModel(name="Mikal Json")

    db_session.add_all((admin, star_1, star_2))

    await db_session.commit()

    access_token = jwt_manager.create_access_token({"user_id": admin.id})
    star_1_id = star_1.id
    url = f"/api/v1/cinema/stars/{star_1_id}/"
    payload = {"name": "Mikal Json"}
    response = await client.patch(
        url=url,
        headers={"Authorization": f"Bearer {access_token}"},
        json=payload,
    )

    assert response.status_code == 409, "Expected status code 409"

    assert (
        response.json()["detail"] == "Star with the received name already exists."
    ), "Unexpected error message."

    stmt = select(StarModel).where(StarModel.id == star_1_id)
    result = await db_session.execute(stmt)
    updated_star = result.scalar_one_or_none()

    assert updated_star is not None, "Star should exist."
    assert (updated_star.name == "Bread Pit",), "Updated star name should be Bread Pit."


@pytest.mark.asyncio
async def test_update_star_returns_500_commit_error(
    client, db_session, jwt_manager, seed_user_groups
):
    """
    Validates that the endpoint returns a 500 status code and an appropriate error message
    and the star is not created in the database.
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

    star_before = StarModel(name="Bread Pit")

    db_session.add_all((admin, star_before))
    await db_session.commit()

    access_token = jwt_manager.create_access_token({"user_id": admin.id})
    star_id = star_before.id
    url = f"/api/v1/cinema/stars/{star_id}/"
    payload = {"name": "Mikal Json"}

    with patch("routes.movies.AsyncSession.commit", side_effect=SQLAlchemyError):
        response = await client.patch(
            url=url, json=payload, headers={"Authorization": f"Bearer {access_token}"}
        )

    stmt = select(StarModel).where(StarModel.id == star_id)
    result = await db_session.execute(stmt)
    star_after = result.scalar_one_or_none()

    assert star_after is not None, "Star record should exist in the database."
    assert (
        star_after.name == star_before.name
    ), "Star name after and before update should be the same."
    assert (
        response.status_code == 500
    ), "Expected status code 500 for database commit error."
    assert (
        response.json()["detail"] == "An error occurred during star updating.",
    ), "Unexpected error message for database commit error."
