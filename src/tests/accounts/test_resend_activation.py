from datetime import datetime, timezone, timedelta
from unittest.mock import patch, AsyncMock

import pytest
from sqlalchemy import select, func, delete
from sqlalchemy.exc import SQLAlchemyError

from src.config import get_accounts_email_notificator
from src.main import app
from src.models import UserModel, ActivationTokenModel


@pytest.mark.asyncio
async def test_resend_activation_with_expired_token(
    client, db_session, seed_user_groups, settings
):
    """
    Test resending an activation email replaces an expired activation token.

    Steps:
    - Register a new user.
    - Retrieve the user's activation token.
    - Expire the token manually.
    - Request a new activation email.
    - Verify the expired token was removed.
    - Verify a new activation token was created.
    - Verify the response message.
    - Verify that the data for the notification email is correct.
    """
    registration_payload = {
        "email": "testuser@example.com",
        "password": "StrongPassword123!",
    }

    registration_response = await client.post(
        "/api/v1/cinema/accounts/register/", json=registration_payload
    )
    assert (
        registration_response.status_code == 201
    ), "Expected status code 201 for successful registration."

    stmt = select(UserModel).where(UserModel.email == registration_payload["email"])
    result = await db_session.execute(stmt)
    user = result.scalars().first()

    assert user is not None, "User was not created in the database."
    assert not user.is_active, "Newly registered user should not be active."

    stmt = select(ActivationTokenModel).where(ActivationTokenModel.user_id == user.id)
    result = await db_session.execute(stmt)
    activation_token = result.scalars().first()

    assert (
        activation_token is not None
    ), "Activation token was not created in the database."

    activation_token.expires_at = datetime.now(timezone.utc) - timedelta(hours=24)

    old_token = activation_token.token
    user_id = user.id

    await db_session.commit()

    resend_activation_payload = {
        "email": registration_payload["email"],
    }

    email_sender_mock = AsyncMock()
    app.dependency_overrides[get_accounts_email_notificator] = lambda: email_sender_mock

    activation_resend_response = await client.post(
        "/api/v1/cinema/accounts/activation/resend/",
        json=resend_activation_payload,
    )

    db_session.expire_all()

    stmt = select(ActivationTokenModel).where(ActivationTokenModel.token == old_token)
    result = await db_session.execute(stmt)
    expired_token = result.scalars().first()

    assert (
        activation_resend_response.status_code == 200
    ), "Expected status code 200 for successful resend activation."
    assert (
        expired_token is None
    ), "The activation expired token should have been removed."

    stmt = select(ActivationTokenModel).where(ActivationTokenModel.user_id == user_id)
    result = await db_session.execute(stmt)
    new_token = result.scalars().first()

    assert (
        new_token is not None
    ), "New activation token was not created in the database."
    assert (
        new_token.token != old_token
    ), "New activation token must not be equal expired activation token."

    expires_at = new_token.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)

    assert expires_at > datetime.now(
        timezone.utc
    ), "Activation token is already expired."

    assert (
        activation_resend_response.json()["message"]
        == "If an account with this email exists, an activation link has been sent to your email."
    ), "Activation resend response message mismatch."

    expected_activation_link = (
        f"{settings.BASE_URL}"
        f"{settings.API_VERSION_PREFIX}"
        f"/accounts/activate/?activation_token={activation_token.token}"
    )

    email_sender_mock.send_activation_email.assert_awaited_once_with(
        registration_payload["email"],
        expected_activation_link,
    )

@pytest.mark.asyncio
async def test_resend_activation_with_when_token_not_exists(
    client, db_session, seed_user_groups, settings
):
    """
    Test that a new activation token is created when no existing token is found.

    Steps:
    - Register a new user.
    - Delete the token manually.
    - Request a new activation email.
    - Verify a new activation token was created.
    - Verify the response message.
    - Verify that the data for the notification email is correct.
    """
    registration_payload = {
        "email": "testuser@example.com",
        "password": "StrongPassword123!",
    }

    registration_response = await client.post(
        "/api/v1/cinema/accounts/register/", json=registration_payload
    )
    assert (
        registration_response.status_code == 201
    ), "Expected status code 201 for successful registration."

    stmt = select(UserModel).where(UserModel.email == registration_payload["email"])
    result = await db_session.execute(stmt)
    user = result.scalars().first()

    user_id = user.id

    assert user is not None, "User was not created in the database."
    assert not user.is_active, "Newly registered user should not be active."

    stmt = delete(ActivationTokenModel).where(ActivationTokenModel.user_id == user_id)
    await db_session.execute(stmt)
    await db_session.commit()

    stmt = select(ActivationTokenModel).where(ActivationTokenModel.user_id == user_id)
    result = await db_session.execute(stmt)
    token = result.scalars().first()
    assert token is None, "Token  should not exist in the database."

    resend_activation_payload = {
        "email": registration_payload["email"],
    }

    email_sender_mock = AsyncMock()
    app.dependency_overrides[get_accounts_email_notificator] = lambda: email_sender_mock

    activation_resend_response = await client.post(
        "/api/v1/cinema/accounts/activation/resend/",
        json=resend_activation_payload,
    )

    db_session.expire_all()

    assert (
        activation_resend_response.status_code == 200
    ), "Expected status code 200 for successful resend activation."

    stmt = select(ActivationTokenModel).where(ActivationTokenModel.user_id == user_id)
    result = await db_session.execute(stmt)
    activation_token = result.scalars().first()

    assert (
        activation_token is not None
    ), "New activation token was created in the database."

    assert (
        activation_resend_response.json()["message"]
        == "If an account with this email exists, an activation link has been sent to your email."
    ), "Activation resend response message mismatch."

    expected_activation_link = (
        f"{settings.BASE_URL}"
        f"{settings.API_VERSION_PREFIX}"
        f"/accounts/activate/?activation_token={activation_token.token}"
    )

    email_sender_mock.send_activation_email.assert_awaited_once_with(
        registration_payload["email"],
        expected_activation_link,
    )


@pytest.mark.asyncio
async def test_resend_activation_with_valid_token(client, db_session, seed_user_groups, settings):
    """
    Test that resending activation for a user with a valid activation token
    does not replace the existing token.

    Steps:
    - Register a new user.
    - Retrieve the user's activation token.
    - Request a new activation email.
    - Verify the token was not removed.
    - Verify a new activation token was not created.
    - Verify the response message.
    - Verify that the data for the notification email is correct.

    """
    registration_payload = {
        "email": "testuser@example.com",
        "password": "StrongPassword123!",
    }

    registration_response = await client.post(
        "/api/v1/cinema/accounts/register/", json=registration_payload
    )
    assert (
        registration_response.status_code == 201
    ), "Expected status code 201 for successful registration."

    stmt = select(UserModel).where(UserModel.email == registration_payload["email"])
    result = await db_session.execute(stmt)
    user = result.scalars().first()

    assert user is not None, "User was not created in the database."
    assert not user.is_active, "Newly registered user should not be active."

    stmt = select(ActivationTokenModel).where(ActivationTokenModel.user_id == user.id)
    result = await db_session.execute(stmt)
    activation_token = result.scalars().first()

    assert (
        activation_token is not None
    ), "Activation token was not created in the database."

    token_before = activation_token.token
    user_id = user.id

    resend_activation_payload = {
        "email": registration_payload["email"],
    }

    email_sender_mock = AsyncMock()
    app.dependency_overrides[get_accounts_email_notificator] = lambda: email_sender_mock

    activation_resend_response = await client.post(
        "/api/v1/cinema/accounts/activation/resend/",
        json=resend_activation_payload,
    )

    stmt = select(ActivationTokenModel).where(
        ActivationTokenModel.token == token_before,
        ActivationTokenModel.user_id == user_id,
    )
    result = await db_session.execute(stmt)
    token_after = result.scalars().first()

    assert (
        activation_resend_response.status_code == 200
    ), "Expected status code 200 for successful resend activation."
    assert (
        token_after is not None
    ), "The activation token should exists in the database."

    assert (
        token_after.token == token_before
    ), "Token before activation must be equal token after activation."

    expires_at = token_after.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)

    assert expires_at > datetime.now(
        timezone.utc
    ), "Activation token is already expired."

    assert (
        activation_resend_response.json()["message"]
        == "If an account with this email exists, an activation link has been sent to your email."
    ), "Activation resend response message mismatch."

    expected_activation_link = (
        f"{settings.BASE_URL}"
        f"{settings.API_VERSION_PREFIX}"
        f"/accounts/activate/?activation_token={activation_token.token}"
    )

    email_sender_mock.send_activation_email.assert_awaited_once_with(
        registration_payload["email"],
        expected_activation_link,
    )


@pytest.mark.asyncio
async def test_resend_activation_for_active_user(client, db_session, seed_user_groups):
    """
    Test requesting activation for an already active user
    does not generate a new activation token.

    Steps:
    - Register a new user.
    - Mark the user as active.
    - Request a new activation email.
    - Verify the existing activation token is unchanged.
    - Verify the generic success response is returned.
    """
    registration_payload = {
        "email": "testuser@example.com",
        "password": "StrongPassword123!",
    }

    registration_response = await client.post(
        "/api/v1/cinema/accounts/register/", json=registration_payload
    )
    assert (
        registration_response.status_code == 201
    ), "Expected status code 201 for successful registration."

    stmt = select(UserModel).where(UserModel.email == registration_payload["email"])
    result = await db_session.execute(stmt)
    user = result.scalars().first()

    assert user is not None, "User was not created in the database."
    assert not user.is_active, "Newly registered user should not be active."

    stmt = select(ActivationTokenModel).where(ActivationTokenModel.user_id == user.id)
    result = await db_session.execute(stmt)
    activation_token = result.scalars().first()

    assert (
        activation_token is not None
    ), "Activation token was not created in the database."

    old_token = activation_token.token
    user.is_active = True

    await db_session.commit()

    resend_activation_payload = {
        "email": registration_payload["email"],
    }

    activation_resend_response = await client.post(
        "/api/v1/cinema/accounts/activation/resend/",
        json=resend_activation_payload,
    )

    stmt = select(ActivationTokenModel.token).where(
        ActivationTokenModel.user_id == user.id
    )
    result = await db_session.execute(stmt)
    token = result.scalars().first()

    assert (
        activation_resend_response.status_code == 200
    ), "Expected status code 200 for successful resend activation."

    assert token is not None, "Activation token should remain in the database."

    assert old_token == token, "Activation token should not change."
    assert (
        activation_resend_response.json()["message"]
        == "If an account with this email exists, an activation link has been sent to your email."
    ), "Activation resend response message mismatch."


@pytest.mark.asyncio
async def test_resend_activation_for_not_exists_user(
    client, db_session, seed_user_groups
):
    """
    Test requesting activation for not existing user.

    Steps:
    - Request a new activation email.
    - Check status code.
    - Verify count tokens before request and after request.
    - Verify the generic success response is returned.
    """
    activation_resend_payload = {
        "email": "testuser@example.com",
    }

    stmt = select(func.count(ActivationTokenModel.id))
    result = await db_session.execute(stmt)
    tokens_before = result.scalar()

    activation_resend_response = await client.post(
        "/api/v1/cinema/accounts/activation/resend/",
        json=activation_resend_payload,
    )

    stmt = select(func.count(ActivationTokenModel.id))
    result = await db_session.execute(stmt)
    tokens_after = result.scalar()

    assert (
        activation_resend_response.status_code == 200
    ), "Expected status code 200 for successful resend activation."
    assert tokens_before == tokens_after, "Count tokens before and after mismatch."
    assert (
        activation_resend_response.json()["message"]
        == "If an account with this email exists, an activation link has been sent to your email."
    ), "Activation resend response message mismatch."


@pytest.mark.asyncio
async def test_resend_activation_commit_error(client, db_session, seed_user_groups):
    """
    Test login when a database commit error occurs.

    Validates that the endpoint returns a 500 status code and an appropriate error message
    and the activation token is not created in the database.
    """
    registration_payload = {
        "email": "testuser@example.com",
        "password": "StrongPassword123!",
    }

    registration_response = await client.post(
        "/api/v1/cinema/accounts/register/", json=registration_payload
    )
    assert (
        registration_response.status_code == 201
    ), "Expected status code 201 for successful registration."

    stmt = select(UserModel).where(UserModel.email == registration_payload["email"])
    result = await db_session.execute(stmt)
    user = result.scalars().first()

    assert user is not None, "User was not created in the database."
    assert not user.is_active, "Newly registered user should not be active."

    stmt = select(ActivationTokenModel).where(ActivationTokenModel.user_id == user.id)
    result = await db_session.execute(stmt)
    activation_token = result.scalars().first()

    assert (
        activation_token is not None
    ), "Activation token was not created in the database."

    await db_session.delete(activation_token)
    await db_session.commit()

    activation_resend_payload = {
        "email": registration_payload["email"],
    }

    with patch("routes.accounts.AsyncSession.commit", side_effect=SQLAlchemyError):
        response = await client.post(
            "/api/v1/cinema/accounts/activation/resend/", json=activation_resend_payload
        )

    stmt = select(ActivationTokenModel).where(ActivationTokenModel.user_id == user.id)
    result = await db_session.execute(stmt)
    activation_token = result.scalars().first()

    assert activation_token is None, "Activation token was not created in the database."
    assert (
        response.status_code == 500
    ), "Expected status code 500 for database commit error."
    assert (
        response.json()["detail"] == "Internal server error."
    ), "Unexpected error message for database commit error."
