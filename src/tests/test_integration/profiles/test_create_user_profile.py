import pytest

from sqlalchemy import select
from src.models import UserModel, UserProfileModel


@pytest.mark.asyncio
async def test_successful_registration_creates_user_profile_and_returns_201(
    client, jwt_manager, seed_user_groups, db_session
):
    """
    Test that a user profile is created during successful user registration.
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

    stmt_profile = select(UserProfileModel).where(
        UserProfileModel.user_id == created_user.id
    )
    result = await db_session.execute(stmt_profile)
    user_profile = result.scalars().first()
    assert user_profile is not None, "User profile was not created."
    assert (
        user_profile.user_id == created_user.id
    ), "User profile user_id does not match the created user's id."

    assert user_profile.id is not None, "Profile ID should be generated."
    assert user_profile.first_name is None, "First name should not be set."
    assert user_profile.last_name is None, "Last name should not be set."
    assert user_profile.avatar is None, "Avatar URL should not be set."
    assert user_profile.gender is None, "Gender should not be set."
    assert user_profile.date_of_birth is None, "Date of birth should not be set."
    assert user_profile.info is None, "Info should not be set."
