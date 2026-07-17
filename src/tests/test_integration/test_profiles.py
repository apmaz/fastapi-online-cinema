from datetime import timedelta
from unittest.mock import patch

import pytest
from io import BytesIO
from PIL import Image
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError

from src.models import UserGroupModel, UserGroupEnum, UserModel, UserProfileModel
from src.exceptions import S3FileUploadError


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


@pytest.mark.asyncio
async def test_get_own_profile_returns_401_when_not_authenticated(client):
    """
    Verify that access is denied when the user is not authenticated.
    """
    response = await client.get("/api/v1/cinema/profiles/me/")

    assert (
        response.status_code == 401
    ), "Expected status code 401 for an unauthenticated user."

    assert (
        response.json()["detail"] == "Not authenticated"
    ), "Unexpected error message for an unauthenticated user."


@pytest.mark.asyncio
async def test_get_own_profile_returns_401_for_invalid_access_token(client):
    """
    Verify that users with an invalid access token cannot access the endpoint.
    """
    response = await client.get(
        "/api/v1/cinema/profiles/me/",
        headers={"Authorization": f"Bearer invalid_access_token"},
    )

    assert (
        response.status_code == 401
    ), "Expected status code 401 for an invalid access token."

    assert (
        response.json()["detail"] == "Invalid token."
    ), "Unexpected error message for an invalid token."


@pytest.mark.asyncio
async def test_get_own_profile_returns_401_when_authenticated_user_does_not_exist(
    client, jwt_manager
):
    """
    Verify that access is denied when the user does not exist.
    """
    access_token = jwt_manager.create_access_token({"user_id": 17})

    response = await client.get(
        "/api/v1/cinema/profiles/me/",
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert (
        response.status_code == 401
    ), "Expected status code 401 when the user does not exist."

    assert (
        response.json()["detail"] == "User does not exist."
    ), "Unexpected error message for a nonexistent user."


@pytest.mark.asyncio
async def test_get_own_profile_returns_401_for_expired_access_token(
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
        "/api/v1/cinema/profiles/me/",
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert (
        response.status_code == 401
    ), "Expected status code 401 for token has expired."

    assert (
        response.json()["detail"] == "Token has expired."
    ), "Unexpected error message for token has expired."


@pytest.mark.asyncio
async def test_authenticated_user_can_get_own_profile_returns_200(
    client, jwt_manager, seed_user_groups, db_session
):
    """
    Verify that the endpoint returns the current user's profile.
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
    db_session.add(user)
    await db_session.flush()

    user.profile = UserProfileModel()
    await db_session.commit()

    access_token = jwt_manager.create_access_token({"user_id": user.id})
    response = await client.get(
        "/api/v1/cinema/profiles/me/",
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert response.status_code == 200, "Expected status code 200."
    response_data = response.json()
    assert "user_id" in response_data, "Response should contain 'user_id'."
    assert (
        response_data["user_id"] == user.id
    ), "Response user_id does not match user.id."


@pytest.mark.asyncio
async def test_get_own_profile_returns_404_profile_not_found(
    client, jwt_manager, seed_user_groups, db_session
):
    """
    Verify that the endpoint returns 404 when the user's profile does not found.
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
    db_session.add(user)
    await db_session.commit()

    access_token = jwt_manager.create_access_token({"user_id": user.id})
    response = await client.get(
        "/api/v1/cinema/profiles/me/",
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert response.status_code == 404, "Expected status code 404."
    response_data = response.json()
    assert (
        response_data["detail"] == "User's profile not found"
    ), "Expected error message for not existing a user's profile."


@pytest.mark.asyncio
@pytest.mark.unit
async def test_update_own_profile_with_fake_s3_success_returns_200(
    db_session, seed_user_groups, reset_db, jwt_manager, s3_storage_fake, client
):
    """
    Positive test for updating a user profile.

    Steps:
    1. Create a test user and activate them.
    2. Generate an access token using `jwt_manager`.
    3. Send a profile updating request with an avatar.
    4. Verify that the avatar was uploaded to `FakeS3Storage`.
    5. Verify that the profile was created in the database.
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
    await db_session.flush()

    user.profile = UserProfileModel()
    await db_session.commit()

    access_token = jwt_manager.create_access_token({"user_id": user.id})

    img = Image.new("RGB", (100, 100), color="blue")
    img_bytes = BytesIO()
    img.save(img_bytes, format="JPEG")
    img_bytes.seek(0)

    avatar_key = f"avatar/{user.id}_avatar.jpg"
    profile_url = f"/api/v1/cinema/profiles/me/"
    headers = {"Authorization": f"Bearer {access_token}"}
    files = {
        "first_name": (None, "John"),
        "last_name": (None, "Doe"),
        "gender": (None, "man"),
        "date_of_birth": (None, "1990-01-01"),
        "info": (None, "This is a test profile."),
        "avatar": ("avatar.jpg", img_bytes, "image/jpeg"),
    }

    response = await client.patch(profile_url, headers=headers, files=files)
    assert response.status_code == 200, f"Expected 201, got {response.status_code}"
    profile_data = response.json()

    assert profile_data["first_name"] == "john", "First name does not match."
    assert profile_data["last_name"] == "doe", "Last name does not match."
    assert profile_data["gender"] == "man", "Gender does not match."
    assert (
        profile_data["date_of_birth"] == "1990-01-01"
    ), "Date of birth does not match."
    assert "avatar" in profile_data, "Avatar URL is missing!"

    assert (
        avatar_key in s3_storage_fake.storage
    ), "Avatar file was not uploaded to Fake S3 Storage!"
    expected_url = f"http://fake-s3.local/{avatar_key}"
    actual_url = await s3_storage_fake.get_file_url(avatar_key)
    assert actual_url == expected_url, "Avatar URL does not match expected URL."

    stmt_profile = select(UserProfileModel).where(UserProfileModel.user_id == user.id)
    result_profile = await db_session.execute(stmt_profile)
    profile_in_db = result_profile.scalars().first()
    assert profile_in_db, f"Profile for user {user.id} should exist!"

    assert profile_in_db.first_name == "john", "First name is incorrect!"
    assert profile_in_db.last_name == "doe", "Last name is incorrect!"
    assert profile_in_db.gender == "man", "Gender is incorrect!"
    assert (
        str(profile_in_db.date_of_birth) == "1990-01-01"
    ), "Date of birth is incorrect!"
    assert profile_in_db.info == "This is a test profile.", "Profile info is incorrect!"
    assert (
        profile_in_db.avatar == expected_url
    ), "Avatar key in database does not match!"


@pytest.mark.asyncio
@pytest.mark.unit
async def test_update_own_profile_returns_403_user_not_active(
    db_session, seed_user_groups, reset_db, jwt_manager, s3_storage_fake, client
):
    """
    Verify that the endpoint returns 403 when the user is not active.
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
    db_session.add(user)
    await db_session.flush()

    user.profile = UserProfileModel()
    await db_session.commit()

    access_token = jwt_manager.create_access_token({"user_id": user.id})

    profile_url = f"/api/v1/cinema/profiles/me/"
    headers = {"Authorization": f"Bearer {access_token}"}

    response = await client.patch(profile_url, headers=headers)
    assert response.status_code == 403, f"Expected 403, got {response.status_code}"
    assert response.json()["detail"] == "User is not active", "Unexpected error message"


@pytest.mark.asyncio
async def test_update_own_profile_returns_500_fails_on_s3_upload_error(
    db_session, seed_user_groups, reset_db, jwt_manager, s3_storage_fake, client
):
    """
    Test that profile updating fails if S3 upload fails.

    Steps:
    1. Create and activate a user.
    2. Mock `s3_storage_fake.upload_file` to raise `S3FileUploadError`.
    3. Attempt to update a profile.
    4. Verify that the request fails with 500 Internal Server Error and no profile is updated in the database.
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

    user.profile = UserProfileModel()
    await db_session.commit()

    access_token = jwt_manager.create_access_token({"user_id": user.id})

    img = Image.new("RGB", (100, 100), color="blue")
    img_bytes = BytesIO()
    img.save(img_bytes, format="JPEG")
    img_bytes.seek(0)

    profile_url = f"/api/v1/cinema/profiles/me/"
    headers = {"Authorization": f"Bearer {access_token}"}
    files = {
        "first_name": (None, "John"),
        "last_name": (None, "Doe"),
        "gender": (None, "man"),
        "date_of_birth": (None, "1990-01-01"),
        "info": (None, "This is a test profile."),
        "avatar": ("avatar.jpg", img_bytes, "image/jpeg"),
    }

    with patch.object(
        s3_storage_fake,
        "upload_file",
        side_effect=S3FileUploadError("Simulated S3 failure"),
    ):
        response = await client.patch(profile_url, headers=headers, files=files)

    assert response.status_code == 500, f"Expected 500, got {response.status_code}"
    assert (
        response.json()["detail"] == "Failed to upload avatar. Please try again later."
    ), f"Unexpected error message: {response.json()['detail']}"

    stmt_profile = select(UserProfileModel).where(UserProfileModel.user_id == user.id)
    result_profile = await db_session.execute(stmt_profile)
    profile_in_db = result_profile.scalars().first()
    assert profile_in_db is not None, "Profile should be in the database"
    assert profile_in_db.first_name is None, "Firs name should be None"
    assert profile_in_db.last_name is None, "Last name should be None"
    assert profile_in_db.gender is None, "Gender should be None"
    assert profile_in_db.date_of_birth is None, "Date of birth should be None"
    assert profile_in_db.info is None, "Info should be None"
    assert profile_in_db.avatar is None, "Avatar should be None"


@pytest.mark.asyncio
async def test_update_own_profile_returns_400_commit_error(
    db_session, seed_user_groups, reset_db, jwt_manager, s3_storage_fake, client
):
    """
    Test that profile updating fails when database commit raises SQLAlchemyError.

    Steps:
    1. Create and activate a user.
    2. Mock database commit to raise SQLAlchemyError.
    3. Attempt to update a profile.
    4. Verify that the request returns 400.
    5. Verify that profile data was not saved.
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
    await db_session.flush()

    user.profile = UserProfileModel()
    await db_session.commit()

    access_token = jwt_manager.create_access_token({"user_id": user.id})

    img = Image.new("RGB", (100, 100), color="blue")
    img_bytes = BytesIO()
    img.save(img_bytes, format="JPEG")
    img_bytes.seek(0)

    profile_url = f"/api/v1/cinema/profiles/me/"
    headers = {"Authorization": f"Bearer {access_token}"}
    files = {
        "first_name": (None, "John"),
        "last_name": (None, "Doe"),
        "gender": (None, "man"),
        "date_of_birth": (None, "1990-01-01"),
        "info": (None, "This is a test profile."),
        "avatar": ("avatar.jpg", img_bytes, "image/jpeg"),
    }

    with patch("routes.profiles.AsyncSession.commit", side_effect=SQLAlchemyError):
        response = await client.patch(profile_url, headers=headers, files=files)

    assert response.status_code == 400, f"Expected 400, got {response.status_code}"
    assert (
        response.json()["detail"] == "Invalid input data."
    ), f"Unexpected error message: {response.json()['detail']}"

    stmt_profile = select(UserProfileModel).where(UserProfileModel.user_id == user.id)
    result_profile = await db_session.execute(stmt_profile)
    profile_in_db = result_profile.scalars().first()
    assert profile_in_db is not None, "Profile should be in the database"
    assert profile_in_db.first_name is None, "Firs name should be None"
    assert profile_in_db.last_name is None, "Last name should be None"
    assert profile_in_db.gender is None, "Gender should be None"
    assert profile_in_db.date_of_birth is None, "Date of birth should be None"
    assert profile_in_db.info is None, "Info should be None"
    assert profile_in_db.avatar is None, "Avatar should be None"


@pytest.mark.asyncio
@pytest.mark.unit
@pytest.mark.parametrize(
    "first_name, last_name, expected_error",
    [
        ("John1", "Doe", "John1 contains non-english letters"),
        ("John", "Doe1", "Doe1 contains non-english letters"),
    ],
)
async def test_update_own_profile_returns_422_invalid_name(
    db_session,
    client,
    seed_user_groups,
    jwt_manager,
    first_name,
    last_name,
    expected_error,
):
    """
    Test that profile updating fails if the first_name or last_name contains non-English letters.

    This test sends a profile updating request with invalid names and expects a 422 response
    with an error message containing the specified error text.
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

    profile_url = "/api/v1/cinema/profiles/me/"
    headers = {"Authorization": f"Bearer {access_token}"}
    files = {
        "first_name": (None, first_name),
        "last_name": (None, last_name),
        "gender": (None, "man"),
        "date_of_birth": (None, "1990-01-01"),
        "info": (None, "This is a test profile."),
        "avatar": ("avatar.jpg", BytesIO(b"fake_image"), "image/jpeg"),
    }

    response = await client.patch(profile_url, headers=headers, files=files)

    assert response.status_code == 422, f"Expected 422, got {response.status_code}"
    assert expected_error in str(
        response.json()
    ), f"Unexpected error message: {response.json()}"


@pytest.mark.asyncio
@pytest.mark.unit
async def test_update_own_profile_returns_422_invalid_avatar_format(
    db_session, client, seed_user_groups, jwt_manager
):
    """
    Test that profile updating fails if the avatar has an unsupported format.

    This test sends a profile update request with an avatar file in GIF format,
    which is unsupported. It expects the endpoint to return a 422 status code with an
    error message indicating "Invalid image format".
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

    profile_url = "/api/v1/cinema/profiles/me/"
    headers = {"Authorization": f"Bearer {access_token}"}
    files = {
        "first_name": (None, "John"),
        "last_name": (None, "Doe"),
        "gender": (None, "man"),
        "date_of_birth": (None, "1990-01-01"),
        "info": (None, "This is a test profile."),
        "avatar": ("avatar.gif", BytesIO(b"fake_image"), "image/gif"),
    }

    response = await client.patch(profile_url, headers=headers, files=files)

    assert response.status_code == 422, f"Expected 422, got {response.status_code}"
    assert "Invalid image format" in str(
        response.json()
    ), f"Unexpected error message: {response.json()}"


@pytest.mark.asyncio
@pytest.mark.unit
async def test_update_own_profile_returns_422_avatar_too_large(
    db_session, client, seed_user_groups, jwt_manager
):
    """
    Test that profile updating fails if the avatar exceeds 1MB.

    This test attempts to update a profile using a large JPEG image (created in-memory)
    that exceeds the allowed size limit (1MB). It expects the endpoint to return a 422 status code
    with an error message indicating that the image size exceeds the allowed limit.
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

    img = Image.new("RGB", (10000, 10000), color="blue")
    img_bytes = BytesIO()
    img.save(img_bytes, format="JPEG")
    img_bytes.seek(0)

    profile_url = "/api/v1/cinema/profiles/me/"
    headers = {"Authorization": f"Bearer {access_token}"}
    files = {
        "first_name": (None, "John"),
        "last_name": (None, "Doe"),
        "gender": (None, "man"),
        "date_of_birth": (None, "1990-01-01"),
        "info": (None, "This is a test profile."),
        "avatar": ("avatar.jpg", img_bytes, "image/jpeg"),
    }

    response = await client.patch(profile_url, headers=headers, files=files)
    assert response.status_code == 422, f"Expected 422, got {response.status_code}"
    assert "Image size exceeds 1 MB" in str(
        response.json()
    ), f"Unexpected error message: {response.json()}"


@pytest.mark.asyncio
@pytest.mark.unit
async def test_update_own_profile_returns_422_invalid_gender(
    db_session, client, seed_user_groups, jwt_manager
):
    """
    Test that profile updating fails if gender is invalid.

    This test sends a profile updating request with an invalid gender value ("other").
    It expects the endpoint to return a 422 status code with an error message indicating that
    the gender must be one of the allowed values.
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

    profile_url = "/api/v1/cinema/profiles/me/"
    headers = {"Authorization": f"Bearer {access_token}"}
    files = {
        "first_name": (None, "John"),
        "last_name": (None, "Doe"),
        "gender": (None, "other"),
        "date_of_birth": (None, "1990-01-01"),
        "info": (None, "This is a test profile."),
        "avatar": ("avatar.jpg", BytesIO(b"fake_image"), "image/jpeg"),
    }

    response = await client.patch(profile_url, headers=headers, files=files)

    assert response.status_code == 422, f"Expected 422, got {response.status_code}"
    assert "Input should be" in str(
        response.json()
    ), f"Unexpected error message: {response.json()}"


@pytest.mark.asyncio
@pytest.mark.unit
@pytest.mark.parametrize(
    "birth_date, expected_error",
    [
        ("1800-01-01", "Invalid birth date - year must be greater than 1900."),
        ("2010-01-01", "You must be at least 18 years old to register."),
    ],
)
async def test_update_own_profile_returns_422_invalid_birth_date(
    db_session, client, seed_user_groups, jwt_manager, birth_date, expected_error
):
    """
    Test that profile updating fails if birth_date is invalid.

    This test sends a profile updating request with an invalid birth_date value and expects
    the endpoint to return a 422 status code along with an appropriate error message.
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

    profile_url = "/api/v1/cinema/profiles/me/"
    headers = {"Authorization": f"Bearer {access_token}"}
    files = {
        "first_name": (None, "John"),
        "last_name": (None, "Doe"),
        "gender": (None, "man"),
        "date_of_birth": (None, birth_date),
        "info": (None, "This is a test profile."),
        "avatar": ("avatar.jpg", BytesIO(b"fake_image"), "image/jpeg"),
    }

    response = await client.patch(profile_url, headers=headers, files=files)
    assert response.status_code == 422, f"Expected 422, got {response.status_code}"
    assert expected_error in str(
        response.json()
    ), f"Unexpected error message: {response.json()}"


@pytest.mark.asyncio
@pytest.mark.unit
async def test_update_own_profile_returns_422_empty_info(
    db_session, client, seed_user_groups, jwt_manager
):
    """
    Test that profile updating fails if the info field is empty or contains only spaces.

    This test sends a profile updating request with an invalid info value and expects
    a 422 response with an error message indicating that the info field cannot be empty.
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

    profile_url = "/api/v1/cinema/profiles/me/"
    headers = {"Authorization": f"Bearer {access_token}"}
    files = {
        "first_name": (None, "John"),
        "last_name": (None, "Doe"),
        "gender": (None, "man"),
        "date_of_birth": (None, "1990-01-01"),
        "info": (None, "   "),
        "avatar": ("avatar.jpg", BytesIO(b"fake_image"), "image/jpeg"),
    }

    response = await client.patch(profile_url, headers=headers, files=files)
    assert response.status_code == 422, f"Expected 422, got {response.status_code}"
    assert "Info field cannot be empty or contain only spaces." in str(
        response.json()
    ), f"Unexpected error message: {response.json()}"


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
async def test_moderator_cannot_get_user_profile_as_admin_returns_403(
    client, db_session, jwt_manager, seed_user_groups
):
    """
    Verify that a moderator cannot access the endpoint.
    """
    stmt = select(UserGroupModel).where(UserGroupModel.name == UserGroupEnum.MODERATOR)
    result = await db_session.execute(stmt)
    moderator_group = result.scalars().first()
    assert moderator_group is not None, "Default moderator group should exist."

    moderator = UserModel.create(
        email="testuser@example.com",
        raw_password="StrongPassword123!",
        group_id=moderator_group.id,
    )
    moderator.is_active = True
    db_session.add(moderator)
    await db_session.commit()

    access_token = jwt_manager.create_access_token({"user_id": moderator.id})
    response = await client.get(
        "/api/v1/cinema/profiles/1/admin/",
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert response.status_code == 403, "Moderator user should receive 403 Forbidden."


@pytest.mark.asyncio
async def test_admin_get_user_returns_200_profile_success(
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


@pytest.mark.asyncio
async def test_admin_update_user_profile_returns_401_without_authentication(client):
    """
    Verify that access is denied when the user is not authenticated.
    """
    response = await client.patch("/api/v1/cinema/profiles/1/admin/")

    assert (
        response.status_code == 401
    ), "Expected status code 401 for an unauthenticated user."

    assert (
        response.json()["detail"] == "Not authenticated"
    ), "Unexpected error message for an unauthenticated user."


@pytest.mark.asyncio
async def test_admin_update_user_profile_returns_401_for_invalid_access_token(client):
    """
    Verify that users with an invalid access token cannot access the endpoint.
    """
    response = await client.patch(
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
async def test_admin_update_user_profile_returns_401_when_admin_user_does_not_exist(
    client, jwt_manager
):
    """
    Verify that access is denied when the user does not exist.
    """
    access_token = jwt_manager.create_access_token({"user_id": 17})

    response = await client.patch(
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
async def test_admin_update_user_profile_returns_401_for_expired_access_token(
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
async def test_admin_update_user_profile_returns_403_for_non_admin_user(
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
    response = await client.patch(
        "/api/v1/cinema/profiles/1/admin/",
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert (
        response.status_code == 403
    ), "Authenticated user should receive 403 Forbidden."


@pytest.mark.asyncio
async def test_moderator_cannot_update_user_profile_as_admin_returns_403(
    client, db_session, jwt_manager, seed_user_groups
):
    """
    Verify that a moderator cannot access the endpoint.
    """
    stmt = select(UserGroupModel).where(UserGroupModel.name == UserGroupEnum.MODERATOR)
    result = await db_session.execute(stmt)
    moderator_group = result.scalars().first()
    assert moderator_group is not None, "Default moderator group should exist."

    moderator = UserModel.create(
        email="testuser@example.com",
        raw_password="StrongPassword123!",
        group_id=moderator_group.id,
    )
    moderator.is_active = True
    db_session.add(moderator)
    await db_session.commit()

    access_token = jwt_manager.create_access_token({"user_id": moderator.id})
    response = await client.patch(
        "/api/v1/cinema/profiles/1/admin/",
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert response.status_code == 403, "Moderator user should receive 403 Forbidden."


@pytest.mark.asyncio
@pytest.mark.unit
async def test_admin_update_user_profile_with_fake_s3_success_returns_200(
    db_session, seed_user_groups, reset_db, jwt_manager, s3_storage_fake, client
):
    """
    Positive test for updating a user's profile as an admin.

    Steps:
    1. Create and activate an admin and a regular user.
    2. Generate an access token for the admin.
    3. Send a profile update request with an avatar.
    4. Verify that the avatar was uploaded to FakeS3Storage.
    5. Verify that the profile was updated in the database.
    """
    stmt = select(UserGroupModel).where(UserGroupModel.name == UserGroupEnum.ADMIN)
    result = await db_session.execute(stmt)
    admin_group = result.scalars().first()
    assert admin_group is not None, "Default admin user group should exist."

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
    user.is_active = True
    db_session.add(user)
    await db_session.flush()

    user.profile = UserProfileModel()
    await db_session.commit()

    access_token = jwt_manager.create_access_token({"user_id": admin.id})

    img = Image.new("RGB", (100, 100), color="blue")
    img_bytes = BytesIO()
    img.save(img_bytes, format="JPEG")
    img_bytes.seek(0)

    avatar_key = f"avatar/{user.id}_avatar.jpg"
    profile_url = f"/api/v1/cinema/profiles/{user.id}/admin/"
    headers = {"Authorization": f"Bearer {access_token}"}
    files = {
        "first_name": (None, "John"),
        "last_name": (None, "Doe"),
        "gender": (None, "man"),
        "date_of_birth": (None, "1990-01-01"),
        "info": (None, "This is a test profile."),
        "avatar": ("avatar.jpg", img_bytes, "image/jpeg"),
    }

    response = await client.patch(profile_url, headers=headers, files=files)
    assert response.status_code == 200, f"Expected 200, got {response.status_code}"
    profile_data = response.json()

    assert profile_data["first_name"] == "john", "First name does not match."
    assert profile_data["last_name"] == "doe", "Last name does not match."
    assert profile_data["gender"] == "man", "Gender does not match."
    assert (
        profile_data["date_of_birth"] == "1990-01-01"
    ), "Date of birth does not match."
    assert "avatar" in profile_data, "Avatar URL is missing!"

    assert (
        avatar_key in s3_storage_fake.storage
    ), "Avatar file was not uploaded to Fake S3 Storage!"
    expected_url = f"http://fake-s3.local/{avatar_key}"
    actual_url = await s3_storage_fake.get_file_url(avatar_key)
    assert actual_url == expected_url, "Avatar URL does not match expected URL."

    stmt_profile = select(UserProfileModel).where(UserProfileModel.user_id == user.id)
    result_profile = await db_session.execute(stmt_profile)
    profile_in_db = result_profile.scalars().first()
    assert profile_in_db, f"Profile for user {user.id} should exist!"

    assert profile_in_db.first_name == "john", "First name is incorrect!"
    assert profile_in_db.last_name == "doe", "Last name is incorrect!"
    assert profile_in_db.gender == "man", "Gender is incorrect!"
    assert (
        str(profile_in_db.date_of_birth) == "1990-01-01"
    ), "Date of birth is incorrect!"
    assert profile_in_db.info == "This is a test profile.", "Profile info is incorrect!"
    assert (
        profile_in_db.avatar == expected_url
    ), "Avatar key in database does not match!"


@pytest.mark.asyncio
@pytest.mark.unit
async def test_admin_update_user_profile_returns_404_user_not_fund(
    db_session, seed_user_groups, reset_db, jwt_manager, client
):
    """
    Verify that the endpoint returns 404 when the user not found.
    """
    stmt = select(UserGroupModel).where(UserGroupModel.name == UserGroupEnum.ADMIN)
    result = await db_session.execute(stmt)
    admin_group = result.scalars().first()
    assert admin_group is not None, "Default admin user group should exist."

    admin = UserModel.create(
        email="testadmin@example.com",
        raw_password="StrongPassword123!",
        group_id=admin_group.id,
    )
    admin.is_active = True
    db_session.add(admin)

    await db_session.commit()

    not_existing_user_id = 17
    access_token = jwt_manager.create_access_token({"user_id": admin.id})

    profile_url = f"/api/v1/cinema/profiles/{not_existing_user_id}/admin/"
    headers = {"Authorization": f"Bearer {access_token}"}

    response = await client.patch(profile_url, headers=headers)
    assert response.status_code == 404, f"Expected 404, got {response.status_code}"
    assert response.json()["detail"] == "User not found.", "Unexpected error massage"


@pytest.mark.asyncio
@pytest.mark.unit
async def test_admin_update_user_profile_returns_404_user_profile_not_found(
    db_session, seed_user_groups, reset_db, jwt_manager, client
):
    """
    Verify that the endpoint returns 404 when the user's profile not found.
    """
    stmt = select(UserGroupModel).where(UserGroupModel.name == UserGroupEnum.ADMIN)
    result = await db_session.execute(stmt)
    admin_group = result.scalars().first()
    assert admin_group is not None, "Default admin user group should exist."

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
    user.is_active = True
    db_session.add(user)
    await db_session.flush()

    await db_session.commit()

    access_token = jwt_manager.create_access_token({"user_id": admin.id})

    profile_url = f"/api/v1/cinema/profiles/{user.id}/admin/"
    headers = {"Authorization": f"Bearer {access_token}"}

    response = await client.patch(profile_url, headers=headers)
    assert response.status_code == 404, f"Expected 404, got {response.status_code}"
    assert (
        response.json()["detail"] == "User's profile not found."
    ), "Unexpected error massage"


@pytest.mark.asyncio
@pytest.mark.unit
async def test_admin_update_user_profile_returns_403_user_not_active(
    db_session, seed_user_groups, reset_db, jwt_manager, s3_storage_fake, client
):
    """
    Verify that the endpoint returns 403 when the user is not active.
    """
    stmt = select(UserGroupModel).where(UserGroupModel.name == UserGroupEnum.ADMIN)
    result = await db_session.execute(stmt)
    admin_group = result.scalars().first()
    assert admin_group is not None, "Default admin user group should exist."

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
    user.is_active = False
    db_session.add(user)
    await db_session.flush()

    await db_session.commit()

    access_token = jwt_manager.create_access_token({"user_id": admin.id})

    profile_url = f"/api/v1/cinema/profiles/{user.id}/admin/"
    headers = {"Authorization": f"Bearer {access_token}"}

    response = await client.patch(profile_url, headers=headers)
    assert response.status_code == 403, f"Expected 403, got {response.status_code}"
    assert (
        response.json()["detail"] == "User is not active."
    ), "Unexpected error message"


@pytest.mark.asyncio
async def test_admin_profile_update_returns_500_fails_on_s3_upload_error(
    db_session, seed_user_groups, reset_db, jwt_manager, s3_storage_fake, client
):
    """
    Test that profile updating fails if S3 upload fails.

    Steps:
    1. Create and activate a user.
    2. Mock `s3_storage_fake.upload_file` to raise `S3FileUploadError`.
    3. Attempt to update a profile.
    4. Verify that the request fails with 500 Internal Server Error and no profile is updated in the database.
    """
    stmt = select(UserGroupModel).where(UserGroupModel.name == UserGroupEnum.ADMIN)
    result = await db_session.execute(stmt)
    admin_group = result.scalars().first()
    assert admin_group is not None, "Default admin user group should exist."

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
    user.is_active = True
    db_session.add(user)
    await db_session.flush()

    user.profile = UserProfileModel()
    await db_session.commit()

    access_token = jwt_manager.create_access_token({"user_id": admin.id})

    img = Image.new("RGB", (100, 100), color="blue")
    img_bytes = BytesIO()
    img.save(img_bytes, format="JPEG")
    img_bytes.seek(0)

    profile_url = f"/api/v1/cinema/profiles/{user.id}/admin/"
    headers = {"Authorization": f"Bearer {access_token}"}
    files = {
        "first_name": (None, "John"),
        "last_name": (None, "Doe"),
        "gender": (None, "man"),
        "date_of_birth": (None, "1990-01-01"),
        "info": (None, "This is a test profile."),
        "avatar": ("avatar.jpg", img_bytes, "image/jpeg"),
    }

    with patch.object(
        s3_storage_fake,
        "upload_file",
        side_effect=S3FileUploadError("Simulated S3 failure"),
    ):
        response = await client.patch(profile_url, headers=headers, files=files)

    assert response.status_code == 500, f"Expected 500, got {response.status_code}"
    assert (
        response.json()["detail"] == "Failed to upload avatar. Please try again later."
    ), f"Unexpected error message: {response.json()['detail']}"

    stmt_profile = select(UserProfileModel).where(UserProfileModel.user_id == user.id)
    result_profile = await db_session.execute(stmt_profile)
    profile_in_db = result_profile.scalars().first()
    assert profile_in_db is not None, "Profile should be in the database"
    assert profile_in_db.first_name is None, "Firs name should be None"
    assert profile_in_db.last_name is None, "Last name should be None"
    assert profile_in_db.gender is None, "Gender should be None"
    assert profile_in_db.date_of_birth is None, "Date of birth should be None"
    assert profile_in_db.info is None, "Info should be None"
    assert profile_in_db.avatar is None, "Avatar should be None"


@pytest.mark.asyncio
async def test_admin_update_user_profile_returns_400_commit_error(
    db_session, seed_user_groups, reset_db, jwt_manager, s3_storage_fake, client
):
    """
    Test that profile updating fails when database commit raises SQLAlchemyError.

    Steps:
    1. Create and activate a user.
    2. Mock database commit to raise SQLAlchemyError.
    3. Attempt to update a profile.
    4. Verify that the request returns 400.
    5. Verify that profile data was not saved.
    """
    stmt = select(UserGroupModel).where(UserGroupModel.name == UserGroupEnum.ADMIN)
    result = await db_session.execute(stmt)
    admin_group = result.scalars().first()
    assert admin_group is not None, "Default admin user group should exist."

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
    user.is_active = True
    db_session.add(user)
    await db_session.flush()

    user.profile = UserProfileModel()
    await db_session.commit()

    access_token = jwt_manager.create_access_token({"user_id": admin.id})

    img = Image.new("RGB", (100, 100), color="blue")
    img_bytes = BytesIO()
    img.save(img_bytes, format="JPEG")
    img_bytes.seek(0)

    profile_url = f"/api/v1/cinema/profiles/{user.id}/admin/"
    headers = {"Authorization": f"Bearer {access_token}"}
    files = {
        "first_name": (None, "John"),
        "last_name": (None, "Doe"),
        "gender": (None, "man"),
        "date_of_birth": (None, "1990-01-01"),
        "info": (None, "This is a test profile."),
        "avatar": ("avatar.jpg", img_bytes, "image/jpeg"),
    }

    with patch("routes.profiles.AsyncSession.commit", side_effect=SQLAlchemyError):
        response = await client.patch(profile_url, headers=headers, files=files)

    assert response.status_code == 400, f"Expected 400, got {response.status_code}"
    assert (
        response.json()["detail"] == "Invalid input data."
    ), f"Unexpected error message: {response.json()['detail']}"

    stmt_profile = select(UserProfileModel).where(UserProfileModel.user_id == user.id)
    result_profile = await db_session.execute(stmt_profile)
    profile_in_db = result_profile.scalars().first()
    assert profile_in_db is not None, "Profile should be in the database"
    assert profile_in_db.first_name is None, "Firs name should be None"
    assert profile_in_db.last_name is None, "Last name should be None"
    assert profile_in_db.gender is None, "Gender should be None"
    assert profile_in_db.date_of_birth is None, "Date of birth should be None"
    assert profile_in_db.info is None, "Info should be None"
    assert profile_in_db.avatar is None, "Avatar should be None"


@pytest.mark.asyncio
@pytest.mark.unit
@pytest.mark.parametrize(
    "first_name, last_name, expected_error",
    [
        ("John1", "Doe", "John1 contains non-english letters"),
        ("John", "Doe1", "Doe1 contains non-english letters"),
    ],
)
async def test_admin_profile_update_returns_422_invalid_name(
    db_session,
    client,
    seed_user_groups,
    jwt_manager,
    first_name,
    last_name,
    expected_error,
):
    """
    Test that profile updating fails if the first_name or last_name contains non-English letters.

    This test sends a profile updating request with invalid names and expects a 422 response
    with an error message containing the specified error text.
    """

    stmt = select(UserGroupModel).where(UserGroupModel.name == UserGroupEnum.ADMIN)
    result = await db_session.execute(stmt)
    admin_group = result.scalars().first()
    assert admin_group is not None, "Default admin user group should exist."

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
    user.is_active = True
    db_session.add(user)
    await db_session.flush()

    user.profile = UserProfileModel()
    await db_session.commit()

    access_token = jwt_manager.create_access_token({"user_id": admin.id})

    profile_url = f"/api/v1/cinema/profiles/{user.id}/admin/"
    headers = {"Authorization": f"Bearer {access_token}"}
    files = {
        "first_name": (None, first_name),
        "last_name": (None, last_name),
        "gender": (None, "man"),
        "date_of_birth": (None, "1990-01-01"),
        "info": (None, "This is a test profile."),
        "avatar": ("avatar.jpg", BytesIO(b"fake_image"), "image/jpeg"),
    }

    response = await client.patch(profile_url, headers=headers, files=files)

    assert response.status_code == 422, f"Expected 422, got {response.status_code}"
    assert expected_error in str(
        response.json()
    ), f"Unexpected error message: {response.json()}"


@pytest.mark.asyncio
@pytest.mark.unit
async def test_admin_update_profile_returns_422_invalid_avatar_format(
    db_session, client, seed_user_groups, jwt_manager
):
    """
    Test that profile updating fails if the avatar has an unsupported format.

    This test sends a profile update request with an avatar file in GIF format,
    which is unsupported. It expects the endpoint to return a 422 status code with an
    error message indicating "Invalid image format".
    """
    stmt = select(UserGroupModel).where(UserGroupModel.name == UserGroupEnum.ADMIN)
    result = await db_session.execute(stmt)
    admin_group = result.scalars().first()
    assert admin_group is not None, "Default admin user group should exist."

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
    user.is_active = True
    db_session.add(user)
    await db_session.flush()

    user.profile = UserProfileModel()
    await db_session.commit()

    access_token = jwt_manager.create_access_token({"user_id": admin.id})

    profile_url = f"/api/v1/cinema/profiles/{user.id}/admin/"
    headers = {"Authorization": f"Bearer {access_token}"}
    files = {
        "first_name": (None, "John"),
        "last_name": (None, "Doe"),
        "gender": (None, "man"),
        "date_of_birth": (None, "1990-01-01"),
        "info": (None, "This is a test profile."),
        "avatar": ("avatar.gif", BytesIO(b"fake_image"), "image/gif"),
    }

    response = await client.patch(profile_url, headers=headers, files=files)

    assert response.status_code == 422, f"Expected 422, got {response.status_code}"
    assert "Invalid image format" in str(
        response.json()
    ), f"Unexpected error message: {response.json()}"


@pytest.mark.asyncio
@pytest.mark.unit
async def test_admin_update_profile_returns_422_avatar_too_large(
    db_session, client, seed_user_groups, jwt_manager
):
    """
    Test that profile updating fails if the avatar exceeds 1MB.

    This test attempts to update a profile using a large JPEG image (created in-memory)
    that exceeds the allowed size limit (1MB). It expects the endpoint to return a 422 status code
    with an error message indicating that the image size exceeds the allowed limit.
    """
    stmt = select(UserGroupModel).where(UserGroupModel.name == UserGroupEnum.ADMIN)
    result = await db_session.execute(stmt)
    admin_group = result.scalars().first()
    assert admin_group is not None, "Default admin user group should exist."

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
    user.is_active = True
    db_session.add(user)
    await db_session.flush()

    user.profile = UserProfileModel()
    await db_session.commit()

    access_token = jwt_manager.create_access_token({"user_id": admin.id})

    img = Image.new("RGB", (10000, 10000), color="blue")
    img_bytes = BytesIO()
    img.save(img_bytes, format="JPEG")
    img_bytes.seek(0)

    profile_url = f"/api/v1/cinema/profiles/{user.id}/admin/"
    headers = {"Authorization": f"Bearer {access_token}"}
    files = {
        "first_name": (None, "John"),
        "last_name": (None, "Doe"),
        "gender": (None, "man"),
        "date_of_birth": (None, "1990-01-01"),
        "info": (None, "This is a test profile."),
        "avatar": ("avatar.jpg", img_bytes, "image/jpeg"),
    }

    response = await client.patch(profile_url, headers=headers, files=files)
    assert response.status_code == 422, f"Expected 422, got {response.status_code}"
    assert "Image size exceeds 1 MB" in str(
        response.json()
    ), f"Unexpected error message: {response.json()}"


@pytest.mark.asyncio
@pytest.mark.unit
async def test_admin_update_profile_returns_422_invalid_gender(
    db_session, client, seed_user_groups, jwt_manager
):
    """
    Test that profile updating fails if gender is invalid.

    This test sends a profile updating request with an invalid gender value ("other").
    It expects the endpoint to return a 422 status code with an error message indicating that
    the gender must be one of the allowed values.
    """
    stmt = select(UserGroupModel).where(UserGroupModel.name == UserGroupEnum.ADMIN)
    result = await db_session.execute(stmt)
    admin_group = result.scalars().first()
    assert admin_group is not None, "Default admin user group should exist."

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
    user.is_active = True
    db_session.add(user)
    await db_session.flush()

    user.profile = UserProfileModel()
    await db_session.commit()

    access_token = jwt_manager.create_access_token({"user_id": admin.id})

    profile_url = f"/api/v1/cinema/profiles/{user.id}/admin/"
    headers = {"Authorization": f"Bearer {access_token}"}
    files = {
        "first_name": (None, "John"),
        "last_name": (None, "Doe"),
        "gender": (None, "other"),
        "date_of_birth": (None, "1990-01-01"),
        "info": (None, "This is a test profile."),
        "avatar": ("avatar.jpg", BytesIO(b"fake_image"), "image/jpeg"),
    }

    response = await client.patch(profile_url, headers=headers, files=files)

    assert response.status_code == 422, f"Expected 422, got {response.status_code}"
    assert "Input should be" in str(
        response.json()
    ), f"Unexpected error message: {response.json()}"


@pytest.mark.asyncio
@pytest.mark.unit
@pytest.mark.parametrize(
    "birth_date, expected_error",
    [
        ("1800-01-01", "Invalid birth date - year must be greater than 1900."),
        ("2010-01-01", "You must be at least 18 years old to register."),
    ],
)
async def test_admin_profile_update_returns_422_invalid_birth_date(
    db_session, client, seed_user_groups, jwt_manager, birth_date, expected_error
):
    """
    Test that profile updating fails if birth_date is invalid.

    This test sends a profile updating request with an invalid birth_date value and expects
    the endpoint to return a 422 status code along with an appropriate error message.
    """
    stmt = select(UserGroupModel).where(UserGroupModel.name == UserGroupEnum.ADMIN)
    result = await db_session.execute(stmt)
    admin_group = result.scalars().first()
    assert admin_group is not None, "Default admin user group should exist."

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
    user.is_active = True
    db_session.add(user)
    await db_session.flush()

    user.profile = UserProfileModel()
    await db_session.commit()

    access_token = jwt_manager.create_access_token({"user_id": admin.id})

    profile_url = f"/api/v1/cinema/profiles/{user.id}/admin/"
    headers = {"Authorization": f"Bearer {access_token}"}
    files = {
        "first_name": (None, "John"),
        "last_name": (None, "Doe"),
        "gender": (None, "man"),
        "date_of_birth": (None, birth_date),
        "info": (None, "This is a test profile."),
        "avatar": ("avatar.jpg", BytesIO(b"fake_image"), "image/jpeg"),
    }

    response = await client.patch(profile_url, headers=headers, files=files)
    assert response.status_code == 422, f"Expected 422, got {response.status_code}"
    assert expected_error in str(
        response.json()
    ), f"Unexpected error message: {response.json()}"


@pytest.mark.asyncio
@pytest.mark.unit
async def test_admin_update_profile_returns_422_empty_info(
    db_session, client, seed_user_groups, jwt_manager
):
    """
    Test that profile updating fails if the info field is empty or contains only spaces.

    This test sends a profile updating request with an invalid info value and expects
    a 422 response with an error message indicating that the info field cannot be empty.
    """
    stmt = select(UserGroupModel).where(UserGroupModel.name == UserGroupEnum.ADMIN)
    result = await db_session.execute(stmt)
    admin_group = result.scalars().first()
    assert admin_group is not None, "Default admin user group should exist."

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
    user.is_active = True
    db_session.add(user)
    await db_session.flush()

    user.profile = UserProfileModel()
    await db_session.commit()

    access_token = jwt_manager.create_access_token({"user_id": admin.id})

    profile_url = f"/api/v1/cinema/profiles/{user.id}/admin/"
    headers = {"Authorization": f"Bearer {access_token}"}
    files = {
        "first_name": (None, "John"),
        "last_name": (None, "Doe"),
        "gender": (None, "man"),
        "date_of_birth": (None, "1990-01-01"),
        "info": (None, "   "),
        "avatar": ("avatar.jpg", BytesIO(b"fake_image"), "image/jpeg"),
    }

    response = await client.patch(profile_url, headers=headers, files=files)
    assert response.status_code == 422, f"Expected 422, got {response.status_code}"
    assert "Info field cannot be empty or contain only spaces." in str(
        response.json()
    ), f"Unexpected error message: {response.json()}"
