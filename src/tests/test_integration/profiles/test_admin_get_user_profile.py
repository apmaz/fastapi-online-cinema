from datetime import timedelta

import pytest
from sqlalchemy import select

from src.models import UserGroupModel, UserGroupEnum, UserModel, UserProfileModel


@pytest.mark.asyncio
async def test_admin_get_user_profile_returns_401_without_authentication(client):
    """
    Verify that access is denied when the user is not authenticated.
    """
    response = await client.get("/api/v1/cinema/profiles/1/admin/")

    assert (
        response.status_code == 401
    ), "Expected status code 401 for an unauthenticated user."

    assert (
        response.json()["detail"] == "Not authenticated"
    ), "Unexpected error message for an unauthenticated user."


@pytest.mark.asyncio
async def test_admin_get_user_profile_returns_401_for_invalid_access_token(client):
    """
    Verify that users with an invalid access token cannot access the endpoint.
    """
    response = await client.get(
        "/api/v1/cinema/profiles/1/admin/",
        headers={"Authorization": f"Bearer invalid_access_token"},
    )

    assert (
        response.status_code == 401
    ), "Expected status code 401 for an invalid access token."

    assert (
        response.json()["detail"] == "Invalid token."
    ), "Unexpected error message for an invalid token."


@pytest.mark.asyncio
async def test_admin_get_user_profile_returns_401_when_admin_user_does_not_exist(
    client, jwt_manager
):
    """
    Verify that access is denied when the user does not exist.
    """
    access_token = jwt_manager.create_access_token({"user_id": 17})

    response = await client.get(
        "/api/v1/cinema/profiles/1/admin/",
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert (
        response.status_code == 401
    ), "Expected status code 401 when the user does not exist."

    assert (
        response.json()["detail"] == "User does not exist."
    ), "Unexpected error message for a nonexistent user."


@pytest.mark.asyncio
async def test_admin_get_user_profile_returns_401_for_expired_access_token(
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
        "/api/v1/cinema/profiles/1/admin/",
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert (
        response.status_code == 401
    ), "Expected status code 401 for token has expired."

    assert (
        response.json()["detail"] == "Token has expired."
    ), "Unexpected error message for token has expired."


@pytest.mark.asyncio
async def test_admin_get_user_profile_returns_403_for_non_admin_user(
    client, db_session, jwt_manager, seed_user_groups
):
    """
    Verify that non admin user cannot access the endpoint.
    """
    stmt = select(UserGroupModel).where(UserGroupModel.name == UserGroupEnum.USER)
    result = await db_session.execute(stmt)
    user_group = result.scalars().first()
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
    response = await client.get(
        "/api/v1/cinema/profiles/1/admin/",
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert (
        response.status_code == 403
    ), "Authenticated user should receive 403 Forbidden."


@pytest.mark.asyncio
async def test_admin_get_user_profile_returns_200_success(
    client, jwt_manager, seed_user_groups, db_session
):
    """
    Verify that an admin can retrieve a user's profile.
    """
    stmt = select(UserGroupModel).where(UserGroupModel.name == UserGroupEnum.ADMIN)
    result = await db_session.execute(stmt)
    admin_group = result.scalars().first()
    assert admin_group is not None, "Default admin group should exist."

    await db_session.commit()
    stmt = select(UserGroupModel).where(UserGroupModel.name == UserGroupEnum.USER)
    result = await db_session.execute(stmt)
    user_group = result.scalars().first()
    assert user_group is not None, "Default user group should exist."

    admin = UserModel.create(
        email="testadmin@example.com",
        raw_password="StrongPassword123!",
        group_id=admin_group.id,
    )
    admin.is_active = True
    db_session.add(admin)

    user = UserModel.create(
        email="testuser@example.com",
        raw_password="StrongPassword123!",
        group_id=user_group.id,
    )
    db_session.add(user)
    await db_session.flush()

    user.profile = UserProfileModel()
    await db_session.commit()

    access_token = jwt_manager.create_access_token({"user_id": admin.id})
    response = await client.get(
        f"/api/v1/cinema/profiles/{user.id}/admin/",
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert response.status_code == 200, "Expected status code 200."
    response_data = response.json()
    assert "user_id" in response_data, "Response should contain 'user_id'."
    assert (
        response_data["user_id"] == user.id
    ), "Response user_id does not match user.id."


@pytest.mark.asyncio
async def test_admin_get_user_profile_returns_404_user_not_found(
    client, jwt_manager, seed_user_groups, db_session
):
    """
    Verify that the endpoint returns 404 when an admin requests a user does not found.
    """
    stmt = select(UserGroupModel).where(UserGroupModel.name == UserGroupEnum.ADMIN)
    result = await db_session.execute(stmt)
    admin_group = result.scalars().first()
    assert admin_group is not None, "Default admin group should exist."

    admin = UserModel.create(
        email="testadmin@example.com",
        raw_password="StrongPassword123!",
        group_id=admin_group.id,
    )
    admin.is_active = True
    db_session.add(admin)

    await db_session.commit()

    not_exist_user_id = 17
    access_token_admin = jwt_manager.create_access_token({"user_id": admin.id})

    response = await client.get(
        f"/api/v1/cinema/profiles/{not_exist_user_id}/admin/",
        headers={"Authorization": f"Bearer {access_token_admin}"},
    )

    assert response.status_code == 404, "Expected status code 404."
    assert response.json()["detail"] == "User not found"


@pytest.mark.asyncio
async def test_admin_get_user_profile_returns_404_profile_not_found(
    client, jwt_manager, seed_user_groups, db_session
):
    """
    Verify that the endpoint returns 404 when an admin requests a user's profile does not found.
    """
    stmt = select(UserGroupModel).where(UserGroupModel.name == UserGroupEnum.ADMIN)
    result = await db_session.execute(stmt)
    admin_group = result.scalars().first()
    assert admin_group is not None, "Default admin group should exist."

    stmt = select(UserGroupModel).where(UserGroupModel.name == UserGroupEnum.USER)
    result = await db_session.execute(stmt)
    user_group = result.scalars().first()
    assert user_group is not None, "Default user group should exist."

    admin = UserModel.create(
        email="testadmin@example.com",
        raw_password="StrongPassword123!",
        group_id=admin_group.id,
    )
    admin.is_active = True
    db_session.add(admin)

    user = UserModel.create(
        email="testuser@example.com",
        raw_password="StrongPassword123!",
        group_id=user_group.id,
    )
    db_session.add(user)
    await db_session.flush()

    await db_session.commit()

    access_token_admin = jwt_manager.create_access_token({"user_id": admin.id})

    response = await client.get(
        f"/api/v1/cinema/profiles/{user.id}/admin/",
        headers={"Authorization": f"Bearer {access_token_admin}"},
    )

    assert response.status_code == 404, "Expected status code 404."
    assert response.json()["detail"] == "User's profile not found"
