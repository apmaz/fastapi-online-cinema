from unittest.mock import AsyncMock

import pytest
from sqlalchemy import select
from sqlalchemy.orm import joinedload

from src.config import get_accounts_email_notificator
from src.main import app
from src.models import UserModel, ActivationTokenModel


@pytest.mark.asyncio
async def test_activate_account_success(client, db_session, seed_user_groups, settings):
    """
    Test successful activation of a user account.

    Steps:
    - Register a new user.
    - Verify the user is inactive.
    - Activate the user using the activation token.
    - Verify the user is activated and the token is deleted.
    - Verify that the data for the notification email is correct.
    """
    registration_payload = {
        "email": "testuser@example.com",
        "password": "StrongPassword123!",
    }

    email_sender_mock = AsyncMock()
    app.dependency_overrides[get_accounts_email_notificator] = lambda: email_sender_mock

    registration_response = await client.post(
        "/api/v1/cinema/accounts/register/", json=registration_payload
    )
    assert (
        registration_response.status_code == 201
    ), "Expected status code 201 for successful registration."

    stmt = (
        select(UserModel)
        .options(joinedload(UserModel.activation_token))
        .where(UserModel.email == registration_payload["email"])
    )
    result = await db_session.execute(stmt)
    user = result.scalars().first()
    assert user is not None, "User was not created in the database."
    assert not user.is_active, "Newly registered user should not be active."

    assert (
        user.activation_token is not None and user.activation_token.token is not None
    ), "Activation token was not created in the database."

    activation_payload = {
        "email": registration_payload["email"],
        "token": user.activation_token.token,
    }

    activation_response = await client.post(
        f"/api/v1/cinema/accounts/activate/?activation_token={user.activation_token.token}",
        json=activation_payload,
    )
    assert (
        activation_response.status_code == 200
    ), "Expected status code 200 for successful activation."
    assert (
        activation_response.json()["message"] == "Successfully activated your account."
    )

    stmt = (
        select(UserModel)
        .options(joinedload(UserModel.activation_token))
        .where(UserModel.email == registration_payload["email"])
    )
    result = await db_session.execute(stmt)
    user = result.scalars().first()
    await db_session.refresh(user)
    assert user.is_active, "User should be active after successful activation."

    stmt = select(ActivationTokenModel).where(ActivationTokenModel.user_id == user.id)
    result = await db_session.execute(stmt)
    token = result.scalars().first()
    assert (
        token is None
    ), "Activation token should be deleted after successful activation."

    expected_login_link = f"{settings.BASE_URL}{settings.API_VERSION_PREFIX}/accounts/login/"

    email_sender_mock.send_activation_complete_email.assert_awaited_once_with(
        registration_payload["email"],
        expected_login_link,
    )
