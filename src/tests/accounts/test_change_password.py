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
async def test_change_password_returns_401_when_not_authenticated(client):
    """
    Verify that access is denied when the user is not authenticated.
    """
    response = await client.patch(
        "/api/v1/cinema/accounts/change-password/",
    )

    assert (
        response.status_code == 401
    ), "Expected status code 401 for an unauthenticated user."

    assert (
        response.json()["detail"] == "Not authenticated"
    ), "Unexpected error message for an unauthenticated user."


@pytest.mark.asyncio
async def test_change_password_returns_401_for_invalid_access_token(client):
    """
    Verify that users with an invalid access token cannot access the endpoint.
    """
    response = await client.patch(
        "/api/v1/cinema/accounts/change-password/",
        headers={"Authorization": f"Bearer invalid_access_token"},
    )

    assert (
        response.status_code == 401
    ), "Expected status code 401 for an invalid access token."

    assert (
        response.json()["detail"] == "Invalid token."
    ), "Unexpected error message for an invalid token."


@pytest.mark.asyncio
async def test_change_password_returns_401_when_user_does_not_exist(
    client, jwt_manager
):
    """
    Verify that access is denied when the user does not exist.
    """
    access_token = jwt_manager.create_access_token({"user_id": 17})

    response = await client.patch(
        "/api/v1/cinema/accounts/change-password/",
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert (
        response.status_code == 401
    ), "Expected status code 401 when the user does not exist."

    assert (
        response.json()["detail"] == "User does not exist."
    ), "Unexpected error message for a nonexistent user."


@pytest.mark.asyncio
async def test_change_password_returns_401_for_expired_access_token(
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
        "/api/v1/cinema/accounts/change-password/",
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert (
        response.status_code == 401
    ), "Expected status code 401 for token has expired."

    assert (
        response.json()["detail"] == "Token has expired."
    ), "Unexpected error message for token has expired."


@pytest.mark.asyncio
async def test_change_password_does_not_return_401_for_authenticated_user(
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
        "/api/v1/cinema/accounts/change-password/",
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert (
        response.status_code != 401
    ), "Authenticated user should not receive 401 Unauthorized."


@pytest.mark.asyncio
async def test_change_password_success(
    client, db_session, seed_user_groups, jwt_manager
):
    """
    Test successful change password request.

    Steps:
    - Create an active user in the database.
    - Log in as the user.
    - Send a password change request.
    - Log in with the new password.
    - Verify that the endpoint returns a 200 status code.
    - Verify that the old and new tokens are different.
    - Verify that it is not possible to log in with the old password.
    """
    user_payload = {
        "email": "testuser@example.com",
        "password": "OldStrongPassword123!",
    }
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

    user_id = user.id

    login_payload_before = {
        "email": user_payload["email"],
        "password": user_payload["password"],
    }

    login_response_before = await client.post(
        "/api/v1/cinema/accounts/login/", json=login_payload_before
    )
    assert (
        login_response_before.status_code == 201
    ), "Expected status code 201 for successful login."

    stmt = select(RefreshTokenModel.token).where(RefreshTokenModel.user_id == user_id)
    result = await db_session.execute(stmt)
    token_record_before = result.scalars().first()

    old_token = token_record_before

    assert token_record_before is not None, "Refresh token should exist."

    login_data_before = login_response_before.json()
    access_token = login_data_before["access_token"]

    db_session.expire_all()

    password_payload = {
        "old_password": "OldStrongPassword123!",
        "new_password": "NewStrongPassword123!",
    }

    change_password_response = await client.patch(
        "/api/v1/cinema/accounts/change-password/",
        headers={"Authorization": f"Bearer {access_token}"},
        json=password_payload,
    )

    assert (
        change_password_response.status_code == 200
    ), "Expected status code 200 for successful password change."

    assert (
        change_password_response.json()["message"]
    ) == "Password changed successfully.", "Unexpected error message"

    db_session.expire_all()

    login_payload_after = {
        "email": user_payload["email"],
        "password": password_payload["new_password"],
    }

    login_response_after = await client.post(
        "/api/v1/cinema/accounts/login/", json=login_payload_after
    )

    assert (
        login_response_after.status_code == 201
    ), "Expected status code 201 for successful login."

    stmt = select(RefreshTokenModel.token).where(RefreshTokenModel.user_id == user_id)
    result = await db_session.execute(stmt)
    token_record_after = result.scalars().first()

    new_token = token_record_after

    assert (
        old_token != new_token
    ), "Refresh token before and refresh token after should not be equal."

    login_response_after = await client.post(
        "/api/v1/cinema/accounts/login/", json=login_payload_before
    )
    assert (
        login_response_after.status_code == 401
    ), "Expected status code 401 for not successful login."

    assert (
        login_response_after.json()["detail"] == "Invalid email or password."
    ), "Unexpected error message."


@pytest.mark.asyncio
async def test_change_password_with_incorrect_old_password(
    client, db_session, seed_user_groups, jwt_manager
):
    """
    Test password change with an incorrect old password.

    Steps:
    - Create an active user in the database.
    - Log in as the user.
    - Send a password change request with an incorrect old password.
    - Verify that the endpoint returns a 401 status code.
    - Verify that the endpoint returns the correct error message.
    """
    user_payload = {
        "email": "testuser@example.com",
        "password": "OldStrongPassword123!",
    }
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

    login_response = await client.post(
        "/api/v1/cinema/accounts/login/", json=login_payload
    )
    assert (
        login_response.status_code == 201
    ), "Expected status code 201 for successful login."

    access_token = login_response.json()["access_token"]

    password_payload = {
        "old_password": "IncorrectOldStrongPassword123!",
        "new_password": "NewStrongPassword123!",
    }

    change_password_response = await client.patch(
        "/api/v1/cinema/accounts/change-password/",
        headers={"Authorization": f"Bearer {access_token}"},
        json=password_payload,
    )

    assert (
        change_password_response.status_code == 401
    ), "Expected status code 401 when the old password is incorrect."

    assert (
        change_password_response.json()["detail"]
    ) == "Incorrect old password.", "Unexpected error message"


@pytest.mark.asyncio
async def test_change_password_with_same_old_and_new_password(
    client, db_session, seed_user_groups, jwt_manager
):
    """
    Test password change when the old and new passwords are the same.

    Steps:
    - Create an active user in the database.
    - Log in as the user.
    - Send a password change request where the old and new passwords are the same.
    - Verify that the endpoint returns a 400 status code.
    - Verify that the endpoint returns the correct error message.
    """
    user_payload = {
        "email": "testuser@example.com",
        "password": "OldStrongPassword123!",
    }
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

    login_response = await client.post(
        "/api/v1/cinema/accounts/login/", json=login_payload
    )
    assert (
        login_response.status_code == 201
    ), "Expected status code 201 for successful login."

    access_token = login_response.json()["access_token"]

    password_payload = {
        "old_password": "OldStrongPassword123!",
        "new_password": "OldStrongPassword123!",
    }

    change_password_response = await client.patch(
        "/api/v1/cinema/accounts/change-password/",
        headers={"Authorization": f"Bearer {access_token}"},
        json=password_payload,
    )

    assert (
        change_password_response.status_code == 400
    ), "Expected status code 400 when the old and new passwords are the same."

    assert (
        change_password_response.json()["detail"]
        == "New password can't be the same as old password."
    ), "Expected the correct error message."


@pytest.mark.asyncio
async def test_change_password_database_commit_error(
    client, db_session, seed_user_groups, jwt_manager
):
    """
    Test password change when a database commit error occurs.

    Steps:
    - Create an active user in the database.
    - Log in as the user.
    - Send a password change request.
    - Simulate a database commit failure.
    - Verify that the endpoint returns a 500 status code.
    - Verify that the user's refresh token remains unchanged.
    """
    user_payload = {
        "email": "testuser@example.com",
        "password": "OldStrongPassword123!",
    }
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

    user_id = user.id

    login_payload = {
        "email": user_payload["email"],
        "password": user_payload["password"],
    }

    login_response = await client.post(
        "/api/v1/cinema/accounts/login/", json=login_payload
    )

    assert (
        login_response.status_code == 201
    ), "Expected status code 201 for successful login."
    assert (
        "access_token" in login_response.json()
    ), "Access token is missing in the response."
    assert (
        "refresh_token" in login_response.json()
    ), "Refresh token is missing in the response."
    assert login_response.json()["access_token"], "Access token is empty."
    assert login_response.json()["refresh_token"], "Refresh token is empty."

    stmt = select(RefreshTokenModel.token).where(RefreshTokenModel.user_id == user_id)
    result = await db_session.execute(stmt)
    token_record_before = result.scalars().first()

    refresh_token_before = token_record_before

    assert token_record_before is not None, "Refresh token should exist."

    access_token = login_response.json()["access_token"]

    db_session.expire_all()

    password_payload = {
        "old_password": "OldStrongPassword123!",
        "new_password": "NewStrongPassword123!",
    }

    with patch("routes.accounts.AsyncSession.commit", side_effect=SQLAlchemyError):
        change_password_response = await client.patch(
            "/api/v1/cinema/accounts/change-password/",
            json=password_payload,
            headers={"Authorization": f"Bearer {access_token}"},
        )

    stmt = select(RefreshTokenModel.token).where(RefreshTokenModel.user_id == user_id)
    result = await db_session.execute(stmt)
    token_record_after = result.scalars().first()

    refresh_token_after = token_record_after

    assert (
        refresh_token_before == refresh_token_after
    ), "Refresh token before and refresh token after should be equal."

    assert (
        change_password_response.status_code == 500
    ), "Expected status code 500 when a database commit error occurs."

    assert (
        change_password_response.json()["detail"]
    ) == "An error occurred while changing the password.", "Unexpected error message"
