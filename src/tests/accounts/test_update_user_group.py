from datetime import timedelta
from unittest.mock import patch

import pytest
from sqlalchemy import select, delete
from sqlalchemy.exc import SQLAlchemyError

from src.models import (
    UserModel,
    UserGroupModel,
    UserGroupEnum,
)


@pytest.mark.asyncio
async def test_update_user_group_returns_401_when_not_authenticated(client):
    """
    Verify that access is denied when the user is not authenticated.
    """
    response = await client.patch(
        "/api/v1/cinema/accounts/users/17/group/",
    )

    assert (
        response.status_code == 401
    ), "Expected status code 401 for an unauthenticated user."

    assert (
        response.json()["detail"] == "Not authenticated"
    ), "Unexpected error message for an unauthenticated user."


@pytest.mark.asyncio
async def test_update_user_group_returns_401_for_invalid_access_token(client):
    """
    Verify that users with an invalid access token cannot access the endpoint.
    """
    response = await client.patch(
        "/api/v1/cinema/accounts/users/17/group/",
        headers={"Authorization": f"Bearer invalid_access_token"},
    )

    assert (
        response.status_code == 401
    ), "Expected status code 401 for an invalid access token."

    assert (
        response.json()["detail"] == "Invalid token."
    ), "Unexpected error message for an invalid token."


@pytest.mark.asyncio
async def test_update_user_group_returns_401_when_user_does_not_exist(
    client, jwt_manager
):
    """
    Verify that access is denied when the user does not exist.
    """
    access_token = jwt_manager.create_access_token({"user_id": 17})

    response = await client.patch(
        "/api/v1/cinema/accounts/users/17/group/",
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert (
        response.status_code == 401
    ), "Expected status code 401 when the user does not exist."

    assert (
        response.json()["detail"] == "User does not exist."
    ), "Unexpected error message for a nonexistent user."


@pytest.mark.asyncio
async def test_update_user_group_returns_401_for_expired_access_token(
    client,
    jwt_manager,
):
    """
    Verify that users with an expired access token cannot access the endpoint.
    """
    access_token = jwt_manager.create_access_token(
        {"user_id": 17}, expires_delta=timedelta(days=-1)
    )
    response = await client.patch(
        "/api/v1/cinema/accounts/users/17/group/",
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert (
        response.status_code == 401
    ), "Expected status code 401 for token has expired."

    assert (
        response.json()["detail"] == "Token has expired."
    ), "Unexpected error message for token has expired."


@pytest.mark.asyncio
async def test_update_user_group_returns_403_for_authenticated_user(
    client, db_session, jwt_manager, seed_user_groups
):
    """
    Verify that an authenticated user cannot access the endpoint.
    """
    user_payload = {"email": "testuser@example.com", "password": "StrongPassword123!"}

    stmt = select(UserGroupModel).where(UserGroupModel.name == UserGroupEnum.USER)
    result = await db_session.execute(stmt)
    user_group = result.scalars().first()
    assert user_group is not None, "Default user group should exist."

    user = UserModel.create(
        email=user_payload["email"],
        raw_password=user_payload["password"],
        group_id=user_group.id,
    )
    user.is_active = True
    db_session.add(user)
    await db_session.commit()

    access_token = jwt_manager.create_access_token({"user_id": user.id})
    user_id = user.id
    response = await client.patch(
        "/api/v1/cinema/accounts/users/{user_id}/group/",
        headers={"Authorization": f"Bearer {access_token}"},
        params={"user_id": user_id},
    )

    assert (
        response.status_code == 403
    ), "Authenticated user should receive 403 Forbidden."


@pytest.mark.asyncio
async def test_update_user_group_returns_403_for_moderator(
    client, db_session, jwt_manager, seed_user_groups
):
    """
    Verify that a moderator cannot access the endpoint.
    """
    user_payload = {"email": "testuser@example.com", "password": "StrongPassword123!"}

    stmt = select(UserGroupModel).where(UserGroupModel.name == UserGroupEnum.MODERATOR)
    result = await db_session.execute(stmt)
    user_group = result.scalars().first()
    assert user_group is not None, "Default user group should exist."

    user = UserModel.create(
        email=user_payload["email"],
        raw_password=user_payload["password"],
        group_id=user_group.id,
    )
    user.is_active = True
    db_session.add(user)
    await db_session.commit()

    access_token = jwt_manager.create_access_token({"user_id": user.id})

    response = await client.patch(
        "/api/v1/cinema/accounts/users/{user_id}/group/",
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert (
        response.status_code == 403
    ), "Expected status code 403 Forbidden for a moderator."


@pytest.mark.asyncio
async def test_update_user_group_return_422_for_admin(
    client, db_session, jwt_manager, seed_user_groups
):
    """
    Verify that an admin user can access the endpoint.
    """
    user_payload = {"email": "testuser@example.com", "password": "StrongPassword123!"}

    stmt = select(UserGroupModel).where(UserGroupModel.name == UserGroupEnum.ADMIN)
    result = await db_session.execute(stmt)
    user_group = result.scalars().first()
    assert user_group is not None, "Default user group should exist."

    user = UserModel.create(
        email=user_payload["email"],
        raw_password=user_payload["password"],
        group_id=user_group.id,
    )
    user.is_active = True
    db_session.add(user)
    await db_session.commit()

    access_token = jwt_manager.create_access_token({"user_id": user.id})

    response = await client.patch(
        "/api/v1/cinema/accounts/users/{user_id}/group/",
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert response.status_code == 422, "Expected status code 422 for an admin user."


@pytest.mark.asyncio
async def test_update_user_group_success_for_admin(
    client, db_session, jwt_manager, seed_user_groups
):
    """
    Verify that only an admin user can change a user's group.
    """
    admin_payload = {"email": "testadmin@example.com", "password": "StrongPassword123!"}
    user_payload = {"email": "testuser@example.com", "password": "StrongPassword123!"}

    stmt = select(UserGroupModel).where(UserGroupModel.name == UserGroupEnum.ADMIN)
    result = await db_session.execute(stmt)
    admin_group = result.scalars().first()
    assert admin_group is not None, "Default admin group should exist."

    stmt = select(UserGroupModel).where(UserGroupModel.name == UserGroupEnum.MODERATOR)
    result = await db_session.execute(stmt)
    moderator_group = result.scalars().first()
    assert moderator_group is not None, "Default moderator group should exist."

    stmt = select(UserGroupModel).where(UserGroupModel.name == UserGroupEnum.USER)
    result = await db_session.execute(stmt)
    user_group = result.scalars().first()
    assert user_group is not None, "Default user group should exist."

    admin = UserModel.create(
        email=admin_payload["email"],
        raw_password=admin_payload["password"],
        group_id=admin_group.id,
    )
    admin.is_active = True
    db_session.add(admin)

    user = UserModel.create(
        email=user_payload["email"],
        raw_password=user_payload["password"],
        group_id=user_group.id,
    )
    user.is_active = True
    db_session.add(user)

    await db_session.commit()

    access_token = jwt_manager.create_access_token({"user_id": admin.id})

    user_id = user.id
    moderator_group_id = moderator_group.id

    response = await client.patch(
        f"/api/v1/cinema/accounts/users/{user_id}/group/",
        params={"group_id": moderator_group_id},
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert response.status_code == 200, "Expected status code 200 for an admin user."
    assert response.json()["message"] == "User group changed successfully."

    db_session.expire_all()

    stmt = select(UserModel).where(UserModel.id == user_id)
    result = await db_session.execute(stmt)
    user = result.scalars().first()
    assert user is not None, "User should exist in the database."
    assert (
        user.group_id == moderator_group_id
    ), f"Expected user group.id {moderator_group_id}"


@pytest.mark.asyncio
async def test_update_user_group_not_found_user_group_error(
    client, db_session, jwt_manager, seed_user_groups
):
    """
    Verify that updating a user's group endpoint returns 404 when the target user group does not exist.
    """
    admin_payload = {"email": "testadmin@example.com", "password": "StrongPassword123!"}
    user_payload = {"email": "testuser@example.com", "password": "StrongPassword123!"}

    stmt = select(UserGroupModel).where(UserGroupModel.name == UserGroupEnum.ADMIN)
    result = await db_session.execute(stmt)
    admin_group = result.scalars().first()
    assert admin_group is not None, "Default admin group should exist."

    stmt = select(UserGroupModel).where(UserGroupModel.name == UserGroupEnum.MODERATOR)
    result = await db_session.execute(stmt)
    moderator_group = result.scalars().first()
    assert moderator_group is not None, "Default moderator group should exist."

    moderator_group_id = moderator_group.id

    stmt = delete(UserGroupModel).where(UserGroupModel.name == UserGroupEnum.MODERATOR)
    await db_session.execute(stmt)

    stmt = select(UserGroupModel).where(UserGroupModel.name == UserGroupEnum.MODERATOR)
    result = await db_session.execute(stmt)
    moderator_group = result.scalars().first()
    assert moderator_group is None, "The moderator user group should be deleted."

    stmt = select(UserGroupModel).where(UserGroupModel.name == UserGroupEnum.USER)
    result = await db_session.execute(stmt)
    user_group = result.scalars().first()
    assert user_group is not None, "Default user group should exist."

    admin = UserModel.create(
        email=admin_payload["email"],
        raw_password=admin_payload["password"],
        group_id=admin_group.id,
    )
    admin.is_active = True
    db_session.add(admin)

    user = UserModel.create(
        email=user_payload["email"],
        raw_password=user_payload["password"],
        group_id=user_group.id,
    )
    user.is_active = True
    db_session.add(user)

    await db_session.commit()

    access_token = jwt_manager.create_access_token({"user_id": admin.id})

    user_id = user.id

    response = await client.patch(
        f"/api/v1/cinema/accounts/users/{user_id}/group/",
        params={"group_id": moderator_group_id},
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert (
        response.status_code == 404
    ), "Expected status code 404 if user group not found."
    assert response.json()["detail"] == "User group not found."


@pytest.mark.asyncio
async def test_update_user_group_not_found_user_error(
    client, db_session, jwt_manager, seed_user_groups
):
    """
    Verify that the user group update endpoint returns 404 when the target user does not exist.
    """
    admin_payload = {
        "email": "testadmin@example.com",
        "password": "StrongPassword123!",
    }

    stmt = select(UserGroupModel).where(UserGroupModel.name == UserGroupEnum.ADMIN)
    result = await db_session.execute(stmt)
    admin_group = result.scalars().first()
    assert admin_group is not None, "Default admin group should exist."

    stmt = select(UserGroupModel).where(UserGroupModel.name == UserGroupEnum.MODERATOR)
    result = await db_session.execute(stmt)
    moderator_group = result.scalars().first()
    assert moderator_group is not None, "Default moderator group should exist."

    admin = UserModel.create(
        email=admin_payload["email"],
        raw_password=admin_payload["password"],
        group_id=admin_group.id,
    )
    admin.is_active = True
    db_session.add(admin)

    await db_session.commit()

    access_token = jwt_manager.create_access_token({"user_id": admin.id})

    non_existent_user_id = 17
    moderator_group_id = moderator_group.id

    response = await client.patch(
        f"/api/v1/cinema/accounts/users/{non_existent_user_id}/group/",
        params={"group_id": moderator_group_id},
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert response.status_code == 404, "Expected status code 404 if user not found."
    assert (
        response.json()["detail"] == "User not found."
    ), "Unexpected error message when the user is not found."


@pytest.mark.asyncio
async def test_update_user_group_user_already_has_this_group(
    client, db_session, jwt_manager, seed_user_groups
):
    """
    Verify that the user already has the requested group
    """
    admin_payload = {"email": "testadmin@example.com", "password": "StrongPassword123!"}
    user_payload = {"email": "testuser@example.com", "password": "StrongPassword123!"}

    stmt = select(UserGroupModel).where(UserGroupModel.name == UserGroupEnum.ADMIN)
    result = await db_session.execute(stmt)
    admin_group = result.scalars().first()
    assert admin_group is not None, "Default admin group should exist."

    stmt = select(UserGroupModel).where(UserGroupModel.name == UserGroupEnum.USER)
    result = await db_session.execute(stmt)
    user_group = result.scalars().first()
    assert user_group is not None, "Default user group should exist."

    admin = UserModel.create(
        email=admin_payload["email"],
        raw_password=admin_payload["password"],
        group_id=admin_group.id,
    )
    admin.is_active = True
    db_session.add(admin)

    user = UserModel.create(
        email=user_payload["email"],
        raw_password=user_payload["password"],
        group_id=user_group.id,
    )
    user.is_active = True
    db_session.add(user)

    await db_session.commit()

    access_token = jwt_manager.create_access_token({"user_id": admin.id})

    user_id = user.id
    user_group_id = user_group.id

    response = await client.patch(
        f"/api/v1/cinema/accounts/users/{user_id}/group/",
        params={"group_id": user_group_id},
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert (
        response.status_code == 200
    ), "Expected status code 200 when the user already has the requested group."
    assert response.json()["message"] == "User already has this group."


@pytest.mark.asyncio
async def test_update_user_group_commit_error(
    client, db_session, jwt_manager, seed_user_groups
):
    """
    Verify that the endpoint returns a 500 status code,
    an appropriate error message, and does not update the user's group.
    """
    admin_payload = {"email": "testadmin@example.com", "password": "StrongPassword123!"}
    user_payload = {"email": "testuser@example.com", "password": "StrongPassword123!"}

    stmt = select(UserGroupModel).where(UserGroupModel.name == UserGroupEnum.ADMIN)
    result = await db_session.execute(stmt)
    admin_group = result.scalars().first()
    assert admin_group is not None, "Default admin group should exist."

    stmt = select(UserGroupModel).where(UserGroupModel.name == UserGroupEnum.MODERATOR)
    result = await db_session.execute(stmt)
    moderator_group = result.scalars().first()
    assert moderator_group is not None, "Default moderator group should exist."

    stmt = select(UserGroupModel).where(UserGroupModel.name == UserGroupEnum.USER)
    result = await db_session.execute(stmt)
    user_group = result.scalars().first()
    assert user_group is not None, "Default user group should exist."

    admin = UserModel.create(
        email=admin_payload["email"],
        raw_password=admin_payload["password"],
        group_id=admin_group.id,
    )
    admin.is_active = True
    db_session.add(admin)

    user = UserModel.create(
        email=user_payload["email"],
        raw_password=user_payload["password"],
        group_id=user_group.id,
    )
    user.is_active = True
    db_session.add(user)

    await db_session.commit()

    access_token = jwt_manager.create_access_token({"user_id": admin.id})

    user_id = user.id
    moderator_group_id = moderator_group.id
    user_group_id = user_group.id

    with patch("routes.accounts.AsyncSession.commit", side_effect=SQLAlchemyError):
        response = await client.patch(
            f"/api/v1/cinema/accounts/users/{user_id}/group/",
            params={"group_id": moderator_group_id},
            headers={"Authorization": f"Bearer {access_token}"},
        )

    assert response.status_code == 500, "Expected status code 500."
    assert (
        response.json()["detail"]
        == "An error occurred while changing the user's group."
    ), "Unexpected error message for database commit error."

    db_session.expire_all()

    stmt = select(UserModel).where(UserModel.id == user_id)
    result = await db_session.execute(stmt)
    user = result.scalars().first()
    assert user is not None, "User should exist in the database."
    assert user.group_id == user_group_id, f"Expected user group.id {user_group_id}"
