from datetime import timedelta
from unittest.mock import patch

import pytest
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError

from src.models import (
    UserModel,
    UserGroupModel,
    UserGroupEnum,
    RefreshTokenModel,
)


@pytest.mark.asyncio
async def test_logout_returns_401_when_not_authenticated(client):
    """
    Verify that access is denied when the user is not authenticated.
    """
    response = await client.post(
        "/api/v1/cinema/accounts/logout/",
    )

    assert (
        response.status_code == 401
    ), "Expected status code 401 for an unauthenticated user."

    assert (
        response.json()["detail"] == "Not authenticated"
    ), "Unexpected error message for an unauthenticated user."


@pytest.mark.asyncio
async def test_logout_returns_401_for_invalid_access_token(client):
    """
    Verify that users with an invalid access token cannot access the endpoint.
    """
    response = await client.post(
        "/api/v1/cinema/accounts/logout/",
        headers={"Authorization": f"Bearer invalid_access_token"},
    )

    assert (
        response.status_code == 401
    ), "Expected status code 401 for an invalid access token."

    assert (
        response.json()["detail"] == "Invalid token."
    ), "Unexpected error message for an invalid token."


@pytest.mark.asyncio
async def test_logout_returns_401_when_user_does_not_exist(client, jwt_manager):
    """
    Verify that access is denied when the user does not exist.
    """
    access_token = jwt_manager.create_access_token({"user_id": 17})

    response = await client.post(
        "/api/v1/cinema/accounts/logout/",
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert (
        response.status_code == 401
    ), "Expected status code 401 when the user does not exist."

    assert (
        response.json()["detail"] == "User does not exist."
    ), "Unexpected error message for a nonexistent user."


@pytest.mark.asyncio
async def test_logout_returns_401_for_expired_access_token(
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
        "/api/v1/cinema/accounts/logout/",
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert (
        response.status_code == 401
    ), "Expected status code 401 for token has expired."

    assert (
        response.json()["detail"] == "Token has expired."
    ), "Unexpected error message for token has expired."


@pytest.mark.asyncio
async def test_logout_does_not_return_401_for_authenticated_user(
    client, db_session, jwt_manager, seed_user_groups
):
    """
    Verify that an authenticated user can access the endpoint.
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

    response = await client.patch(
        "/api/v1/cinema/accounts/logout/",
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert (
        response.status_code != 401
    ), "Authenticated user should not receive 401 Unauthorized."


@pytest.mark.asyncio
async def test_logout_user_success(client, db_session, seed_user_groups, jwt_manager):
    """
    Test success user's logout.

    Validate that the refresh token deleted from database.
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

    login_payload = {
        "email": user_payload["email"],
        "password": user_payload["password"],
    }

    response = await client.post("/api/v1/cinema/accounts/login/", json=login_payload)
    assert response.status_code == 201, "Expected status code 201 for successful login."
    response_data = response.json()
    assert "access_token" in response_data, "Access token is missing in the response."
    assert "refresh_token" in response_data, "Refresh token is missing in the response."
    assert response_data["access_token"], "Access token is empty."
    assert response_data["refresh_token"], "Refresh token is empty."

    access_token_data = jwt_manager.decode_access_token(response_data["access_token"])
    assert (
        access_token_data["user_id"] == user.id
    ), "Access token does not contain correct user ID."

    refresh_token_data = jwt_manager.decode_refresh_token(
        response_data["refresh_token"]
    )
    assert (
        refresh_token_data["user_id"] == user.id
    ), "Refresh token does not contain correct user ID."

    stmt_refresh = select(RefreshTokenModel).where(RefreshTokenModel.user_id == user.id)
    result_refresh = await db_session.execute(stmt_refresh)
    refresh_token_record_before = result_refresh.scalars().first()
    assert (
        refresh_token_record_before is not None
    ), "Refresh token was not stored in the database."
    assert (
        refresh_token_record_before.token == response_data["refresh_token"]
    ), "Stored refresh token does not match."

    response = await client.post(
        "/api/v1/cinema/accounts/logout/",
        headers={"Authorization": f"Bearer {response_data['access_token']}"},
    )
    assert (
        response.status_code == 200
    ), "Expected status code 200 for successful logout."

    stmt_refresh = select(RefreshTokenModel).where(RefreshTokenModel.user_id == user.id)
    result_refresh = await db_session.execute(stmt_refresh)
    refresh_token_record_after = result_refresh.scalars().first()
    assert (
        refresh_token_record_after is None
    ), "Refresh token should be deleted from the database."
    assert (
        response.json()["message"] == "User logged out."
    ), "Unexpected error message for database commit error."


@pytest.mark.asyncio
async def test_logout_commit_error(client, db_session, seed_user_groups, jwt_manager):
    """
    Test logout when a database commit error occurs.

    Validates that the endpoint returns a 500 status code and an appropriate error message
    and the refresh token was not deleted from the database.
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

    login_payload = {
        "email": user_payload["email"],
        "password": user_payload["password"],
    }

    response = await client.post("/api/v1/cinema/accounts/login/", json=login_payload)
    assert response.status_code == 201, "Expected status code 201 for successful login."
    response_data = response.json()
    assert "access_token" in response_data, "Access token is missing in the response."
    assert "refresh_token" in response_data, "Refresh token is missing in the response."
    assert response_data["access_token"], "Access token is empty."
    assert response_data["refresh_token"], "Refresh token is empty."

    access_token_data = jwt_manager.decode_access_token(response_data["access_token"])
    assert (
        access_token_data["user_id"] == user.id
    ), "Access token does not contain correct user ID."

    refresh_token_data = jwt_manager.decode_refresh_token(
        response_data["refresh_token"]
    )
    assert (
        refresh_token_data["user_id"] == user.id
    ), "Refresh token does not contain correct user ID."

    stmt_refresh = select(RefreshTokenModel).where(RefreshTokenModel.user_id == user.id)
    result_refresh = await db_session.execute(stmt_refresh)
    refresh_token_record_before = result_refresh.scalars().first()

    assert (
        refresh_token_record_before is not None
    ), "Refresh token was not stored in the database."
    assert (
        refresh_token_record_before.token == response_data["refresh_token"]
    ), "Stored refresh token does not match."

    with patch("routes.accounts.AsyncSession.commit", side_effect=SQLAlchemyError):
        response = await client.post(
            "/api/v1/cinema/accounts/logout/",
            headers={"Authorization": f"Bearer {response_data['access_token']}"},
        )
    stmt_refresh = select(RefreshTokenModel).where(RefreshTokenModel.user_id == user.id)
    result_refresh = await db_session.execute(stmt_refresh)
    refresh_token_record_after = result_refresh.scalars().first()
    assert (
        refresh_token_record_after is not None
    ), "Refresh token should not be deleted from the database."
    assert (
        response.status_code == 500
    ), "Expected status code 500 for database commit error."
    assert (
        response.json()["detail"] == "Internal server error."
    ), "Unexpected error message for database commit error."
