from datetime import datetime, timezone, timedelta
from unittest.mock import patch

import pytest
from sqlalchemy import select, delete, func
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import joinedload

from src.models import (
    UserModel,
    ActivationTokenModel,
    PasswordResetTokenModel,
    UserGroupModel,
    UserGroupEnum,
    RefreshTokenModel,
)


@pytest.mark.asyncio
async def test_register_user_success(client, db_session, seed_user_groups):
    """
    Test successful user registration.

    Validates that a new user and an activation token are created in the database.
    """
    payload = {"email": "testuser@example.com", "password": "StrongPassword123!"}

    response = await client.post("/api/v1/cinema/accounts/register/", json=payload)
    assert response.status_code == 201, "Expected status code 201 Created."
    response_data = response.json()
    assert response_data["email"] == payload["email"], "Returned email does not match."
    assert "id" in response_data, "Response does not contain user ID."

    stmt_user = select(UserModel).where(UserModel.email == payload["email"])
    result = await db_session.execute(stmt_user)
    created_user = result.scalars().first()
    assert created_user is not None, "User was not created in the database."
    assert (
        created_user.email == payload["email"]
    ), "Created user's email does not match."

    stmt_token = select(ActivationTokenModel).where(
        ActivationTokenModel.user_id == created_user.id
    )
    result = await db_session.execute(stmt_token)
    activation_token = result.scalars().first()
    assert (
        activation_token is not None
    ), "Activation token was not created in the database."
    assert (
        activation_token.user_id == created_user.id
    ), "Activation token's user_id does not match."
    assert activation_token.token is not None, "Activation token has no token value."

    expires_at = activation_token.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)

    assert expires_at > datetime.now(
        timezone.utc
    ), "Activation token is already expired."


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "invalid_password, expected_error",
    [
        ("short", "Password must contain at least 8 characters."),
        ("NoDigitHere!", "Password must contain at least one digit."),
        ("nodigitnorupper@", "Password must contain at least one uppercase letter."),
        ("NOLOWERCASE1@", "Password must contain at least one lower letter."),
        (
            "NoSpecial123",
            "Password must contain at least one special character: @, $, !, %, *, ?, #, &.",
        ),
    ],
)
async def test_register_user_password_validation(
    client, seed_user_groups, invalid_password, expected_error
):
    """
    Test password strength validation in the user registration endpoint.

    Ensures that when an invalid password is provided, the endpoint returns the appropriate
    error message and a 422 status code.

    Args:
        client: The asynchronous HTTP client fixture.
        seed_user_groups: Fixture that seeds the default user groups.
        invalid_password (str): The password to test.
        expected_error (str): The expected error message substring.
    """
    payload = {"email": "testuser@example.com", "password": invalid_password}

    response = await client.post("/api/v1/cinema/accounts/register/", json=payload)
    assert response.status_code == 422, "Expected status code 422 for invalid input."

    response_data = response.json()
    assert expected_error in str(
        response_data
    ), f"Expected error message: {expected_error}"


@pytest.mark.asyncio
async def test_register_user_conflict(client, db_session, seed_user_groups):
    """
    Test user registration conflict.

    Ensures that trying to register a user with an existing email
    returns a 409 Conflict status and the correct error message.

    Args:
        client: The asynchronous HTTP client fixture.
        db_session: The asynchronous database session fixture.
        seed_user_groups: Fixture that seeds default user groups.
    """
    payload = {"email": "conflictuser@example.com", "password": "StrongPassword123!"}

    response_first = await client.post(
        "/api/v1/cinema/accounts/register/", json=payload
    )
    assert (
        response_first.status_code == 201
    ), "Expected status code 201 for the first registration."

    stmt = select(UserModel).where(UserModel.email == payload["email"])
    result = await db_session.execute(stmt)
    created_user = result.scalars().first()
    assert (
        created_user is not None
    ), "User should be created after the first registration."

    response_second = await client.post(
        "/api/v1/cinema/accounts/register/", json=payload
    )
    assert (
        response_second.status_code == 409
    ), "Expected status code 409 for a duplicate registration."

    response_data = response_second.json()
    expected_message = f"A user with this email {payload['email']} already exists."
    assert (
        response_data["detail"] == expected_message
    ), f"Expected error message: {expected_message}"


@pytest.mark.asyncio
async def test_register_user_internal_server_error(
    client, db_session, seed_user_groups
):
    """
    Test server error during user registration.

    Ensures that a 500 Internal Server Error is returned when a database operation fails
    and the user is not created in the database.

    This test patches the commit method of the AsyncSession to simulate a SQLAlchemyError,
    then verifies that the registration endpoint returns the appropriate HTTP 500 error
    with the expected error message.
    """
    payload = {"email": "erroruser@example.com", "password": "StrongPassword123!"}

    with patch("routes.accounts.AsyncSession.commit", side_effect=SQLAlchemyError):
        response = await client.post("/api/v1/cinema/accounts/register/", json=payload)

        assert (
            response.status_code == 500
        ), "Expected status code 500 for internal server error."

        response_data = response.json()
        expected_message = "An error occurred during user creation."
        assert (
            response_data["detail"] == expected_message
        ), f"Expected error message: {expected_message}"

        stmt = select(UserModel).where(UserModel.email == payload["email"])
        result = await db_session.execute(stmt)
        user = result.scalars().first()

        assert user is None, "User should not be created in the database."


@pytest.mark.asyncio
async def test_activate_account_success(client, db_session, seed_user_groups):
    """
    Test successful activation of a user account.

    Steps:
    - Register a new user.
    - Verify the user is inactive.
    - Activate the user using the activation token.
    - Verify the user is activated and the token is deleted.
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


@pytest.mark.asyncio
async def test_activate_user_with_expired_token(client, db_session, seed_user_groups):
    """
    Test activation with an expired token.

    Ensures that the endpoint returns a 400 error when the activation token is expired.
    Steps:
    - Register a new user.
    - Retrieve the user and their activation token.
    - Manually set the token's expiration to a past date.
    - Attempt to activate the account with the expired token.
    - Verify that the response is a 400 error with the expected error message.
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
    assert user is not None, "User should exist in the database."
    assert not user.is_active, "User should not be active before activation."

    stmt_token = select(ActivationTokenModel).where(
        ActivationTokenModel.user_id == user.id
    )
    result_token = await db_session.execute(stmt_token)
    activation_token = result_token.scalars().first()
    assert activation_token is not None, "Activation token should exist for the user."

    activation_token.expires_at = datetime.now(timezone.utc) - timedelta(days=2)
    await db_session.commit()

    activation_payload = {
        "email": registration_payload["email"],
        "token": activation_token.token,
    }
    activation_response = await client.post(
        f"/api/v1/cinema/accounts/activate/?activation_token={activation_token.token}",
        json=activation_payload,
    )

    assert (
        activation_response.status_code == 400
    ), "Expected status code 400 for expired token."
    assert (
        activation_response.json()["detail"] == "Invalid or expired activation token."
    ), "Expected error message for expired token."


@pytest.mark.asyncio
async def test_activate_user_with_deleted_token(client, db_session, seed_user_groups):
    """
    Test activation with a deleted token.

    Ensures that the endpoint returns a 400 error when the activation token has been deleted.

    Steps:
    - Register a new user.
    - Verify that the user is created and inactive.
    - Delete the activation token from the database.
    - Attempt to activate the account using the deleted token.
    - Verify that a 400 error is returned with the appropriate error message.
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
    assert user is not None, "User should exist in the database."
    assert not user.is_active, "User should not be active before activation."

    stmt_token = select(ActivationTokenModel).where(
        ActivationTokenModel.user_id == user.id
    )
    result_token = await db_session.execute(stmt_token)
    activation_token = result_token.scalars().first()
    assert activation_token is not None, "Activation token should exist for the user."

    token_value = activation_token.token

    await db_session.execute(
        delete(ActivationTokenModel).where(
            ActivationTokenModel.id == activation_token.id
        )
    )
    await db_session.commit()

    activation_payload = {"email": registration_payload["email"], "token": token_value}
    activation_response = await client.post(
        f"/api/v1/cinema/accounts/activate/?activation_token={activation_token.token}",
        json=activation_payload,
    )
    assert (
        activation_response.status_code == 400
    ), "Expected status code 400 for deleted token."
    assert (
        activation_response.json()["detail"] == "Invalid or expired activation token."
    ), "Expected error message for deleted token."


@pytest.mark.asyncio
async def test_activate_already_active_user(client, db_session, seed_user_groups):
    """
    Test activation of an already active user.

    Ensures that the endpoint returns a 400 error if the user is already active.
    Steps:
    - Register a new user.
    - Mark the user as active in the database.
    - Attempt to activate the user using the activation token.
    - Verify that a 400 error with the expected error message is returned.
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
    assert user is not None, "User should exist in the database."

    user.is_active = True
    await db_session.commit()

    stmt_token = select(ActivationTokenModel).where(
        ActivationTokenModel.user_id == user.id
    )
    result_token = await db_session.execute(stmt_token)
    activation_token = result_token.scalars().first()
    assert activation_token is not None, "Activation token should exist for the user."

    activation_payload = {
        "email": registration_payload["email"],
        "token": activation_token.token,
    }
    activation_response = await client.post(
        f"/api/v1/cinema/accounts/activate/?activation_token={activation_token.token}",
        json=activation_payload,
    )
    assert (
        activation_response.status_code == 400
    ), "Expected status code 400 for already active user."
    assert (
        activation_response.json()["detail"] == "User account is already active."
    ), "Expected error message for already active user."


@pytest.mark.asyncio
async def test_resend_activation_with_expired_token(
    client, db_session, seed_user_groups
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


@pytest.mark.asyncio
async def test_resend_activation_with_valid_token(client, db_session, seed_user_groups):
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


@pytest.mark.asyncio
async def test_login_user_success(client, db_session, jwt_manager, seed_user_groups):
    """
    Test successful login.

    Validates that access and refresh tokens are returned, the refresh token is stored in the database,
    and both tokens are valid.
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
    refresh_token_record = result_refresh.scalars().first()
    assert (
        refresh_token_record is not None
    ), "Refresh token was not stored in the database."
    assert (
        refresh_token_record.token == response_data["refresh_token"]
    ), "Stored refresh token does not match."

    expires_at = refresh_token_record.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)

    assert expires_at > datetime.now(timezone.utc), "Refresh token is already expired."


@pytest.mark.asyncio
async def test_login_user_invalid_cases(client, db_session, seed_user_groups):
    """
    Test login with invalid cases:
    1. Non-existent user.
    2. Incorrect password for an existing user.
    """
    login_payload = {"email": "nonexistent@example.com", "password": "SomePassword123!"}
    response = await client.post("/api/v1/cinema/accounts/login/", json=login_payload)
    assert (
        response.status_code == 401
    ), "Expected status code 401 for non-existent user."
    assert (
        response.json()["detail"] == "Invalid email or password."
    ), "Unexpected error message for non-existent user."

    user_payload = {"email": "testuser@example.com", "password": "CorrectPassword123!"}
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

    login_payload_incorrect_password = {
        "email": user_payload["email"],
        "password": "WrongPassword123!",
    }
    response = await client.post(
        "/api/v1/cinema/accounts/login/", json=login_payload_incorrect_password
    )
    assert (
        response.status_code == 401
    ), "Expected status code 401 for incorrect password."
    assert (
        response.json()["detail"] == "Invalid email or password."
    ), "Unexpected error message for incorrect password."


@pytest.mark.asyncio
async def test_login_user_inactive_account(client, db_session, seed_user_groups):
    """
    Test login with an inactive user account.

    Validates that the endpoint returns a 403 status code and an appropriate error message
    when attempting to log in with a user whose account is not activated.
    """
    user_payload = {
        "email": "inactiveuser@example.com",
        "password": "StrongPassword123!",
    }

    stmt = select(UserGroupModel).where(UserGroupModel.name == UserGroupEnum.USER)
    result = await db_session.execute(stmt)
    user_group = result.scalars().first()
    assert user_group is not None, "User group not found."

    user = UserModel.create(
        email=user_payload["email"],
        raw_password=user_payload["password"],
        group_id=user_group.id,
    )
    user.is_active = False
    db_session.add(user)
    await db_session.commit()

    login_payload = {
        "email": user_payload["email"],
        "password": user_payload["password"],
    }
    response = await client.post("/api/v1/cinema/accounts/login/", json=login_payload)

    assert response.status_code == 403, "Expected status code 403 for inactive user."
    assert (
        response.json()["detail"] == "User account is not activated."
    ), "Unexpected error message for inactive user."


@pytest.mark.asyncio
async def test_login_user_commit_error(client, db_session, seed_user_groups):
    """
    Test login when a database commit error occurs.

    Validates that the endpoint returns a 500 status code and an appropriate error message
    and the refresh token is not created in the database.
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

    with patch("routes.accounts.AsyncSession.commit", side_effect=SQLAlchemyError):
        response = await client.post(
            "/api/v1/cinema/accounts/login/", json=login_payload
        )

    stmt_refresh = select(RefreshTokenModel).where(RefreshTokenModel.user_id == user.id)
    result_refresh = await db_session.execute(stmt_refresh)
    refresh_token_record = result_refresh.scalars().first()
    assert (
        refresh_token_record is None
    ), "Refresh token should not be created in the database."

    assert (
        response.status_code == 500
    ), "Expected status code 500 for database commit error."
    assert (
        response.json()["detail"] == "An error occurred while processing the request."
    ), "Unexpected error message for database commit error."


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


@pytest.mark.asyncio
async def test_refresh_access_token_success(
    client, db_session, jwt_manager, seed_user_groups
):
    """
    Test successful access token refresh.

    Validates that a new access token is returned when a valid refresh token is provided.
    Steps:
    - Create an active user in the database.
    - Log in the user to obtain a refresh token.
    - Use the refresh token to obtain a new access token.
    - Verify that the new access token contains the correct user ID.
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

    login_response = await client.post(
        "/api/v1/cinema/accounts/login/", json=login_payload
    )
    assert (
        login_response.status_code == 201
    ), "Expected status code 201 for successful login."
    login_data = login_response.json()
    refresh_token = login_data["refresh_token"]

    refresh_payload = {"refresh_token": refresh_token}
    refresh_response = await client.post(
        "/api/v1/cinema/accounts/refresh/", json=refresh_payload
    )
    assert (
        refresh_response.status_code == 200
    ), "Expected status code 200 for successful token refresh."
    refresh_data = refresh_response.json()
    assert "access_token" in refresh_data, "Access token is missing in the response."
    assert refresh_data["access_token"], "Access token is empty."

    access_token_data = jwt_manager.decode_access_token(refresh_data["access_token"])
    assert (
        access_token_data["user_id"] == user.id
    ), "Access token does not contain correct user ID."


@pytest.mark.asyncio
async def test_refresh_access_token_expired_token(client, jwt_manager):
    """
    Test refresh token with expired token.

    Validates that a 400 status code and "Token has expired." message are returned
    when the refresh token is expired.
    """
    expired_token = jwt_manager.create_refresh_token(
        {"user_id": 1}, expires_delta=timedelta(days=-1)
    )

    refresh_payload = {"refresh_token": expired_token}
    refresh_response = await client.post(
        "/api/v1/cinema/accounts/refresh/", json=refresh_payload
    )

    assert (
        refresh_response.status_code == 400
    ), "Expected status code 400 for expired token."
    assert (
        refresh_response.json()["detail"] == "Token has expired."
    ), "Unexpected error message."


@pytest.mark.asyncio
async def test_refresh_access_token_token_not_found(client, jwt_manager):
    """
    Test refresh token when token is not found in the database.

    Validates that a 401 status code and 'Refresh token not found.' message
    are returned when the refresh token is not stored in the database.
    """
    refresh_token = jwt_manager.create_refresh_token({"user_id": 1})
    refresh_payload = {"refresh_token": refresh_token}
    refresh_response = await client.post(
        "/api/v1/cinema/accounts/refresh/", json=refresh_payload
    )

    assert (
        refresh_response.status_code == 401
    ), "Expected status code 401 for token not found."
    assert (
        refresh_response.json()["detail"] == "Refresh token not found."
    ), "Unexpected error message."


@pytest.mark.asyncio
async def test_refresh_access_token_user_not_found(
    client, db_session, jwt_manager, seed_user_groups
):
    """
    Test refresh token when user ID inside the token does not exist in the database.

    Validates that a 404 status code and "User not found." message
    are returned when the user ID in the token is invalid.

    Steps:
    - Generate a refresh token with an invalid user ID.
    - Store the refresh token in the database.
    - Attempt to refresh the access token using the invalid refresh token.
    - Verify that the endpoint returns a 404 error with the expected message.
    """
    refresh_token = jwt_manager.create_refresh_token({"user_id": 17})

    refresh_token_record = RefreshTokenModel.create(
        user_id=17, days_valid=7, token=refresh_token
    )
    db_session.add(refresh_token_record)
    await db_session.commit()

    refresh_payload = {"refresh_token": refresh_token}
    refresh_response = await client.post(
        "/api/v1/cinema/accounts/refresh/", json=refresh_payload
    )

    assert (
        refresh_response.status_code == 404
    ), "Expected status code 404 for non-existent user."
    assert (
        refresh_response.json()["detail"] == "User not found."
    ), "Unexpected error message."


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


@pytest.mark.asyncio
async def test_request_reset_password_success(client, db_session, seed_user_groups):
    """
    Test successful password reset token request.

    Ensures that a password reset token is created for an active user.

    Steps:
    - Register a new user.
    - Mark the user as active.
    - Request a password reset token.
    - Verify that the endpoint returns status 200 and the expected success message.
    - Query the database to confirm that a PasswordResetTokenModel record was created.
    - Verify that the token's expiration date is in the future.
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
    assert user is not None, "User should exist in the database."

    user.is_active = True
    await db_session.commit()

    reset_payload = {"email": registration_payload["email"]}
    reset_response = await client.post(
        "/api/v1/cinema/accounts/reset-password/request/", json=reset_payload
    )
    assert (
        reset_response.status_code == 200
    ), "Expected status code 200 for successful token request."
    assert (
        reset_response.json()["message"]
        == "If you are registered, you will receive an email with instructions."
    ), "Expected success message for password reset token request."

    stmt_token = select(PasswordResetTokenModel).where(
        PasswordResetTokenModel.user_id == user.id
    )
    result_token = await db_session.execute(stmt_token)
    reset_token = result_token.scalars().first()
    assert (
        reset_token is not None
    ), "Password reset token should be created for the user."

    expires_at = reset_token.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)

    assert expires_at > datetime.now(
        timezone.utc
    ), "Password reset token should have a future expiration date."


@pytest.mark.asyncio
async def test_request_reset_password_nonexistent_user(client, db_session):
    """
    Test password reset token request for a non-existent user.

    Ensures that the endpoint responds with a generic success message and that no password reset token is created
    when the email does not exist in the database.
    """
    reset_payload = {"email": "nonexistent@example.com"}

    reset_response = await client.post(
        "/api/v1/cinema/accounts/reset-password/request/", json=reset_payload
    )
    assert (
        reset_response.status_code == 200
    ), "Expected status code 200 for non-existent user request."
    assert (
        reset_response.json()["message"]
        == "If you are registered, you will receive an email with instructions."
    ), "Expected generic success message for non-existent user request."

    stmt = select(func.count(PasswordResetTokenModel.id))
    result = await db_session.execute(stmt)
    reset_token_count = result.scalar_one()
    assert (
        reset_token_count == 0
    ), "No password reset token should be created for non-existent user."


@pytest.mark.asyncio
async def test_request_reset_password_for_inactive_user(
    client, db_session, seed_user_groups
):
    """
    Test password reset token request for a registered but inactive user.

    Ensures that the endpoint returns the generic success message and that no password reset token
    is created when the user is registered but inactive.
    """
    registration_payload = {
        "email": "inactiveuser@example.com",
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
    created_user = result.scalars().first()
    assert created_user is not None, "User should be created in the database."
    assert not created_user.is_active, "User should not be active after registration."

    reset_payload = {"email": registration_payload["email"]}
    reset_response = await client.post(
        "/api/v1/cinema/accounts/reset-password/request/", json=reset_payload
    )
    assert (
        reset_response.status_code == 200
    ), "Expected status code 200 for inactive user password reset request."
    assert (
        reset_response.json()["message"]
        == "If you are registered, you will receive an email with instructions."
    ), "Expected generic success message for inactive user password reset request."

    stmt_tokens = select(func.count(PasswordResetTokenModel.id))
    result_tokens = await db_session.execute(stmt_tokens)
    reset_token_count = result_tokens.scalar_one()
    assert (
        reset_token_count == 0
    ), "No password reset token should be created for an inactive user."


@pytest.mark.asyncio
async def test_request_reset_password_database_commit_error(
    client, db_session, seed_user_groups
):
    """
    Test request reset password when a database commit error occurs.

    Steps:
    - Register a new user.
    - Mark the user as active.
    - Simulate a database commit failure.
    - Verify that the endpoint returns a 500 status code.
    - Verify that password reset token was not created in the database.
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
    assert user is not None, "User should exist in the database."

    user.is_active = True
    await db_session.commit()

    reset_payload = {"email": registration_payload["email"]}

    with patch("routes.accounts.AsyncSession.commit", side_effect=SQLAlchemyError):
        request_reset_password_response = await client.post(
            "/api/v1/cinema/accounts/reset-password/request/",
            json=reset_payload,
        )

    assert (
        request_reset_password_response.status_code == 500
    ), "Expected status code 500 for an error occurred while request reset password"
    assert (
        request_reset_password_response.json()["detail"]
        == "An error occurred while request reset password."
    )

    stmt_tokens = select(func.count(PasswordResetTokenModel.id))
    result_tokens = await db_session.execute(stmt_tokens)
    reset_token_count = result_tokens.scalar_one()
    assert (
        reset_token_count == 0
    ), "No password reset token should be created when an error occurs while requesting a password reset."


@pytest.mark.asyncio
async def test_reset_password_complete_success(client, db_session, seed_user_groups):
    """
    Test the request reset password complete.

    Steps:
    - Register a user.
    - Activate the user.
    - Request a reset password.
    - Request  a reset password complete use the password reset token.
    - Verify that the endpoint returns status 200 and the expected success message.
    - Verify the password is updated in the database.
    """
    registration_payload = {
        "email": "testuser@example.com",
        "password": "OldPassword123!",
    }
    registration_response = await client.post(
        "/api/v1/cinema/accounts/register/", json=registration_payload
    )
    assert (
        registration_response.status_code == 201
    ), "Expected status code 201 for successful registration."

    stmt = select(UserModel).where(UserModel.email == registration_payload["email"])
    result = await db_session.execute(stmt)
    created_user = result.scalars().first()
    assert created_user is not None, "User should be created in the database."

    stmt_token = select(ActivationTokenModel).where(
        ActivationTokenModel.user_id == created_user.id
    )
    result_token = await db_session.execute(stmt_token)
    activation_token = result_token.scalars().first()
    assert (
        activation_token is not None
    ), "Activation token should be created in the database."

    activation_response = await client.post(
        "/api/v1/cinema/accounts/activate/",
        params={"activation_token": activation_token.token},
    )
    assert (
        activation_response.status_code == 200
    ), "Expected status code 200 for successful activation."

    await db_session.refresh(created_user)
    assert created_user.is_active, "User should be active after successful activation."

    reset_request_payload = {"email": registration_payload["email"]}
    reset_request_response = await client.post(
        "/api/v1/cinema/accounts/reset-password/request/", json=reset_request_payload
    )
    assert (
        reset_request_response.status_code == 200
    ), "Expected status code 200 for password reset token request."

    stmt_reset = select(PasswordResetTokenModel).where(
        PasswordResetTokenModel.user_id == created_user.id
    )
    result_reset = await db_session.execute(stmt_reset)
    reset_token_record = result_reset.scalars().first()
    assert (
        reset_token_record is not None
    ), "Password reset token should be created in the database."

    new_password = "NewSecurePassword123!"
    reset_payload = {
        "email": registration_payload["email"],
        "token": reset_token_record.token,
        "password": new_password,
    }
    reset_response = await client.post(
        "/api/v1/cinema/accounts/reset-password/complete/", json=reset_payload
    )
    assert (
        reset_response.status_code == 200
    ), "Expected status code 200 for successful password reset."
    assert (
        reset_response.json()["message"] == "Password reset successfully."
    ), "Unexpected response message for password reset complete."

    await db_session.refresh(created_user)
    assert created_user.verify_password(
        new_password
    ), "Password should be updated successfully in the database."


@pytest.mark.asyncio
async def test_reset_password_complete_invalid_email(client, db_session):
    """
    Test reset password complete with an email that does not exist in the database.

    Validates that the endpoint returns a 400 status code and appropriate error message.
    """
    reset_payload = {
        "email": "nonexistent@example.com",
        "token": "random_token",
        "password": "NewSecurePassword123!",
    }

    response = await client.post(
        "/api/v1/cinema/accounts/reset-password/complete/", json=reset_payload
    )

    assert response.status_code == 400, "Expected status code 400 for invalid email."
    assert (
        response.json()["detail"] == "Invalid email or token."
    ), "Unexpected error message."


@pytest.mark.asyncio
async def test_reset_password_complete_invalid_token(
    client, db_session, seed_user_groups
):
    """
    Test reset password complete with an incorrect token.

    Validates that the endpoint returns a 400 status code and an appropriate error message when an invalid token is provided.
    Also ensures that any invalid token is removed from the database.
    """
    registration_payload = {
        "email": "testuser@example.com",
        "password": "StrongPassword123!",
    }
    response = await client.post(
        "/api/v1/cinema/accounts/register/", json=registration_payload
    )
    assert response.status_code == 201, "User registration failed."

    stmt = select(UserModel).where(UserModel.email == registration_payload["email"])
    result = await db_session.execute(stmt)
    user = result.scalars().first()
    assert user is not None, "User should exist in the database."

    user.is_active = True
    await db_session.commit()

    reset_request_payload = {"email": registration_payload["email"]}
    response = await client.post(
        "/api/v1/cinema/accounts/reset-password/request/", json=reset_request_payload
    )
    assert response.status_code == 200, "Password reset request failed."

    reset_complete_payload = {
        "email": registration_payload["email"],
        "token": "incorrect_token",
        "password": "NewSecurePassword123!",
    }
    response = await client.post(
        "/api/v1/cinema/accounts/reset-password/complete/", json=reset_complete_payload
    )
    assert response.status_code == 400, "Expected status code 400 for invalid token."
    assert (
        response.json()["detail"] == "Invalid email or token."
    ), "Unexpected error message."

    stmt_token = select(PasswordResetTokenModel).where(
        PasswordResetTokenModel.user_id == user.id
    )
    result_token = await db_session.execute(stmt_token)
    token_record = result_token.scalars().first()
    assert token_record is None, "Invalid token was not removed."


@pytest.mark.asyncio
async def test_reset_password_complete_expired_token(
    client, db_session, seed_user_groups
):
    """
    Test reset password complete with an expired token.

    Validates that the endpoint returns a 400 status code and an appropriate error message when the password
    reset token is expired, and verifies that the expired token is removed from the database.
    """
    registration_payload = {
        "email": "testuser@example.com",
        "password": "StrongPassword123!",
    }
    registration_response = await client.post(
        "/api/v1/cinema/accounts/register/", json=registration_payload
    )
    assert registration_response.status_code == 201, "User registration failed."

    stmt = select(UserModel).where(UserModel.email == registration_payload["email"])
    result = await db_session.execute(stmt)
    user = result.scalars().first()
    assert user is not None, "User should exist in the database."

    user.is_active = True
    await db_session.commit()

    reset_request_payload = {"email": registration_payload["email"]}
    reset_request_response = await client.post(
        "/api/v1/cinema/accounts/reset-password/request/", json=reset_request_payload
    )
    assert reset_request_response.status_code == 200, "Password reset request failed."

    stmt_token = select(PasswordResetTokenModel).where(
        PasswordResetTokenModel.user_id == user.id
    )
    result_token = await db_session.execute(stmt_token)
    token_record = result_token.scalars().first()
    assert token_record is not None, "Password reset token not created."

    token_record.expires_at = datetime.now(timezone.utc) - timedelta(days=1)
    await db_session.commit()

    reset_complete_payload = {
        "email": registration_payload["email"],
        "token": token_record.token,
        "password": "NewSecurePassword123!",
    }
    reset_response = await client.post(
        "/api/v1/cinema/accounts/reset-password/complete/", json=reset_complete_payload
    )
    assert (
        reset_response.status_code == 400
    ), "Expected status code 400 for expired token."
    assert (
        reset_response.json()["detail"] == "Invalid email or token."
    ), "Unexpected error message."

    stmt_token_check = select(PasswordResetTokenModel).where(
        PasswordResetTokenModel.user_id == user.id
    )
    result_token_check = await db_session.execute(stmt_token_check)
    expired_token = result_token_check.scalars().first()
    assert expired_token is None, "Expired token was not removed."


@pytest.mark.asyncio
async def test_reset_password_complete_database_error(
    client, db_session, seed_user_groups
):
    """
    Test password reset complete when a database commit raises SQLAlchemyError.

    Validates that the endpoint returns a 500 Internal Server Error and the appropriate error message
    when an error occurs during the password reset process.

    Steps:
    - Register a new user.
    - Mark the user as active.
    - Request a password reset token.
    - Attempt to reset the password while simulating a database commit error.
    - Verify that a 500 error is returned with the expected error message.
    """
    registration_payload = {
        "email": "testuser@example.com",
        "password": "StrongPassword123!",
    }
    registration_response = await client.post(
        "/api/v1/cinema/accounts/register/", json=registration_payload
    )
    assert registration_response.status_code == 201, "User registration failed."

    stmt = select(UserModel).where(UserModel.email == registration_payload["email"])
    result = await db_session.execute(stmt)
    user = result.scalars().first()
    assert user is not None, "User should exist in the database."

    user.is_active = True
    await db_session.commit()

    reset_request_payload = {"email": registration_payload["email"]}
    reset_request_response = await client.post(
        "/api/v1/cinema/accounts/reset-password/request/", json=reset_request_payload
    )
    assert reset_request_response.status_code == 200, "Password reset request failed."

    stmt_token = select(PasswordResetTokenModel).where(
        PasswordResetTokenModel.user_id == user.id
    )
    result_token = await db_session.execute(stmt_token)
    token_record = result_token.scalars().first()
    assert token_record is not None, "Password reset token not created."

    reset_complete_payload = {
        "email": registration_payload["email"],
        "token": token_record.token,
        "password": "NewSecurePassword123!",
    }

    with patch("routes.accounts.AsyncSession.commit", side_effect=SQLAlchemyError):
        reset_response = await client.post(
            "/api/v1/cinema/accounts/reset-password/complete/",
            json=reset_complete_payload,
        )

    assert (
        reset_response.status_code == 500
    ), "Expected status code 500 for SQLAlchemyError."
    assert (
        reset_response.json()["detail"]
        == "An error occurred while resetting the password."
    ), "Unexpected error message for SQLAlchemyError."


@pytest.mark.asyncio
async def test_get_groups_returns_401_when_not_authenticated(client):
    """
    Verify that access is denied when the user is not authenticated.
    """
    response = await client.get(
        "/api/v1/cinema/accounts/groups/",
    )

    assert (
        response.status_code == 401
    ), "Expected status code 401 for an unauthenticated user."

    assert (
        response.json()["detail"] == "Not authenticated"
    ), "Unexpected error message for an unauthenticated user."


@pytest.mark.asyncio
async def test_get_groups_returns_401_for_invalid_access_token(client):
    """
    Verify that users with an invalid access token cannot access the endpoint.
    """
    response = await client.get(
        "/api/v1/cinema/accounts/groups/",
        headers={"Authorization": f"Bearer invalid_access_token"},
    )

    assert (
        response.status_code == 401
    ), "Expected status code 401 for an invalid access token."

    assert (
        response.json()["detail"] == "Invalid token."
    ), "Unexpected error message for an invalid token."


@pytest.mark.asyncio
async def test_get_groups_returns_401_when_user_does_not_exist(client, jwt_manager):
    """
    Verify that access is denied when the user does not exist.
    """
    access_token = jwt_manager.create_access_token({"user_id": 17})

    response = await client.get(
        "/api/v1/cinema/accounts/groups/",
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert (
        response.status_code == 401
    ), "Expected status code 401 when the user does not exist."

    assert (
        response.json()["detail"] == "User does not exist."
    ), "Unexpected error message for a nonexistent user."


@pytest.mark.asyncio
async def test_get_groups_returns_401_for_expired_access_token(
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
        "/api/v1/cinema/accounts/groups/",
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert (
        response.status_code == 401
    ), "Expected status code 401 for token has expired."

    assert (
        response.json()["detail"] == "Token has expired."
    ), "Unexpected error message for token has expired."


@pytest.mark.asyncio
async def test_get_groups_returns_403_for_authenticated_user(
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

    response = await client.get(
        "/api/v1/cinema/accounts/groups/",
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert (
        response.status_code == 403
    ), "Authenticated user should receive 403 Forbidden."


@pytest.mark.asyncio
async def test_get_groups_returns_403_for_moderator(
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

    response = await client.get(
        "/api/v1/cinema/accounts/groups/",
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert (
        response.status_code == 403
    ), "Expected status code 403 Forbidden for a moderator."


@pytest.mark.asyncio
async def test_get_group_return_200_for_admin(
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

    response = await client.get(
        "/api/v1/cinema/accounts/groups/",
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert response.status_code == 200, "Expected status code 200 for an admin user."


@pytest.mark.asyncio
async def test_get_user_groups_for_admin_success(
    client, db_session, jwt_manager, seed_user_groups
):
    """
    Verify that an admin user receives the full list of user groups.
    """
    user_payload = {"email": "testuser@example.com", "password": "StrongPassword123!"}

    stmt = select(UserGroupModel).where(UserGroupModel.name == UserGroupEnum.ADMIN)
    result = await db_session.execute(stmt)
    admin_group = result.scalars().first()
    assert admin_group is not None, "Default user group should exist."

    user = UserModel.create(
        email=user_payload["email"],
        raw_password=user_payload["password"],
        group_id=admin_group.id,
    )
    user.is_active = True
    db_session.add(user)
    await db_session.commit()

    access_token = jwt_manager.create_access_token({"user_id": user.id})

    response = await client.get(
        "/api/v1/cinema/accounts/groups/",
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert response.status_code == 200, "Expected status code 200 for an admin user."

    response_data = response.json()

    assert (
        len(response_data["groups"]) == 3
    ), "Expected 3 groups in the response, but got a different count"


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


@pytest.mark.asyncio
async def test_manually_activate_user_returns_401_when_not_authenticated(client):
    """
    Verify that access is denied when the user is not authenticated.
    """
    response = await client.patch(
        "/api/v1/cinema/accounts/users/17/activate/",
    )

    assert (
        response.status_code == 401
    ), "Expected status code 401 for an unauthenticated user."

    assert (
        response.json()["detail"] == "Not authenticated"
    ), "Unexpected error message for an unauthenticated user."


@pytest.mark.asyncio
async def test_manually_activate_user_returns_401_for_invalid_access_token(client):
    """
    Verify that users with an invalid access token cannot access the endpoint.
    """
    response = await client.patch(
        "/api/v1/cinema/accounts/users/17/activate/",
        headers={"Authorization": f"Bearer invalid_access_token"},
    )

    assert (
        response.status_code == 401
    ), "Expected status code 401 for an invalid access token."

    assert (
        response.json()["detail"] == "Invalid token."
    ), "Unexpected error message for an invalid token."


@pytest.mark.asyncio
async def test_manually_activate_user_returns_401_when_user_does_not_exist(
    client, jwt_manager
):
    """
    Verify that access is denied when the user does not exist.
    """
    access_token = jwt_manager.create_access_token({"user_id": 17})

    response = await client.patch(
        "/api/v1/cinema/accounts/users/17/activate/",
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert (
        response.status_code == 401
    ), "Expected status code 401 when the user does not exist."

    assert (
        response.json()["detail"] == "User does not exist."
    ), "Unexpected error message for a nonexistent user."


@pytest.mark.asyncio
async def test_manually_activate_user_returns_401_for_expired_access_token(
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
        "/api/v1/cinema/accounts/users/17/activate/",
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert (
        response.status_code == 401
    ), "Expected status code 401 for token has expired."

    assert (
        response.json()["detail"] == "Token has expired."
    ), "Unexpected error message for token has expired."


@pytest.mark.asyncio
async def test_manually_activate_user_returns_403_for_authenticated_user(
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
        "/api/v1/cinema/accounts/users/{user_id}/activate/",
        headers={"Authorization": f"Bearer {access_token}"},
        params={"user_id": user_id},
    )

    assert (
        response.status_code == 403
    ), "Authenticated user should receive 403 Forbidden."


@pytest.mark.asyncio
async def test_manually_activate_user_returns_403_for_moderator(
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
        "/api/v1/cinema/accounts/users/{user_id}/activate/",
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert (
        response.status_code == 403
    ), "Expected status code 403 Forbidden for a moderator."


@pytest.mark.asyncio
async def test_manually_activate_user_returns_422_for_admin(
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
        "/api/v1/cinema/accounts/users/{user_id}/activate/",
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert response.status_code == 422, "Expected status code 422 for an admin user."


@pytest.mark.asyncio
async def test_manually_activate_user_success_for_admin(
    client, db_session, jwt_manager, seed_user_groups
):
    """
    Verify that an admin user can manually activate another user.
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
    db_session.add(user)
    assert not user.is_active, "User should not be active."

    await db_session.commit()

    access_token = jwt_manager.create_access_token({"user_id": admin.id})

    user_id = user.id

    response = await client.patch(
        f"/api/v1/cinema/accounts/users/{user_id}/activate/",
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert response.status_code == 200, "Expected status code 200 for an admin user."
    assert response.json()["message"] == "User activated successfully."

    db_session.expire_all()

    stmt = select(UserModel).where(UserModel.id == user_id)
    result = await db_session.execute(stmt)
    user = result.scalars().first()
    assert user is not None, "User should exist in the database."
    assert user.is_active, f"Expected user should be is_active"


@pytest.mark.asyncio
async def test_manually_activate_user_not_found_user_error(
    client, db_session, jwt_manager, seed_user_groups
):
    """
    Verify that the endpoint returns 404 when the user to activate does not exist.
    """
    admin_payload = {
        "email": "testadmin@example.com",
        "password": "StrongPassword123!",
    }

    stmt = select(UserGroupModel).where(UserGroupModel.name == UserGroupEnum.ADMIN)
    result = await db_session.execute(stmt)
    admin_group = result.scalars().first()
    assert admin_group is not None, "Default admin group should exist."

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

    response = await client.patch(
        f"/api/v1/cinema/accounts/users/{non_existent_user_id}/activate/",
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert response.status_code == 404, "Expected status code 404 if user not found."
    assert (
        response.json()["detail"] == "User not found."
    ), "Unexpected error message when the user is not found."


@pytest.mark.asyncio
async def test_manually_activate_user_account_is_already_activated_error(
    client, db_session, jwt_manager, seed_user_groups
):
    """
    Verify that the endpoint returns 409 when the user to activate is already activated.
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

    response = await client.patch(
        f"/api/v1/cinema/accounts/users/{user_id}/activate/",
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert (
        response.status_code == 409
    ), "Expected status code 404 if user account is already activated."
    assert response.json()["detail"] == "User account is already activated."


@pytest.mark.asyncio
async def test_manually_activate_user_commit_error(
    client, db_session, jwt_manager, seed_user_groups
):
    """
    Verify that the endpoint returns a 500 status code, an appropriate error message,
    and does not update the user's activation status.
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
    db_session.add(user)
    assert not user.is_active, "User should not be active."
    await db_session.commit()

    access_token = jwt_manager.create_access_token({"user_id": admin.id})

    user_id = user.id

    with patch("routes.accounts.AsyncSession.commit", side_effect=SQLAlchemyError):
        response = await client.patch(
            f"/api/v1/cinema/accounts/users/{user_id}/activate/",
            headers={"Authorization": f"Bearer {access_token}"},
        )

    assert response.status_code == 500, "Expected status code 500."
    assert (
        response.json()["detail"] == "An error occurred while activating the user."
    ), "Unexpected error message for database commit error."

    db_session.expire_all()

    stmt = select(UserModel).where(UserModel.id == user_id)
    result = await db_session.execute(stmt)
    user = result.scalars().first()
    assert user is not None, "User should exist in the database."
    assert not user.is_active, "User should not be active."
