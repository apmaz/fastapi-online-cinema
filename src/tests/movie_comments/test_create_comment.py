import datetime
from datetime import timedelta
from unittest.mock import patch, AsyncMock, MagicMock

import background_tasks
import pytest
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError

from src.config import get_accounts_email_notificator
from src.main import app
from src.models import UserGroupModel, UserGroupEnum, MovieModel, UserModel, CommentModel


@pytest.mark.asyncio
async def test_create_comment_for_movie_returns_401_when_not_authenticated(client):
    """
    Verify that access is denied when the user is not authenticated.
    """

    response = await client.post("/api/v1/cinema/movies/1/comments/")

    assert (
        response.status_code == 401
    ), "Expected status code 401 for an unauthenticated user."

    assert (
        response.json()["detail"] == "Not authenticated"
    ), "Unexpected error message for an unauthenticated user."


@pytest.mark.asyncio
async def test_create_comment_for_movie_returns_401_for_invalid_access_token(client):
    """
    Verify that users with an invalid access token cannot access the endpoint.
    """
    response = await client.post(
        "/api/v1/cinema/movies/1/comments/",
        headers={"Authorization": f"Bearer invalid_access_token"},
    )

    assert (
        response.status_code == 401
    ), "Expected status code 401 for an invalid access token."

    assert (
        response.json()["detail"] == "Invalid token."
    ), "Unexpected error message for an invalid token."

#
@pytest.mark.asyncio
async def test_create_comment_for_movie_returns_401_when_authenticated_user_does_not_exist(
    client, jwt_manager
):
    """
    Verify that access is denied when the user does not exist.
    """
    access_token = jwt_manager.create_access_token({"user_id": 17})

    response = await client.post(
        "/api/v1/cinema/movies/1/comments/",
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert (
        response.status_code == 401
    ), "Expected status code 401 when the user does not exist."

    assert (
        response.json()["detail"] == "User does not exist."
    ), "Unexpected error message for a nonexistent user."


@pytest.mark.asyncio
async def test_create_comment_for_movie_returns_401_for_expired_access_token(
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
        "/api/v1/cinema/movies/1/comments/",
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert (
        response.status_code == 401
    ), "Expected status code 401 for token has expired."

    assert (
        response.json()["detail"] == "Token has expired."
    ), "Unexpected error message for token has expired."


@pytest.mark.asyncio
async def test_create_comment_for_movie_returns_200_success(
    client, db_session, jwt_manager, seed_user_groups, seed_database
):
    """
    Verify that an authenticated user can create a comment for movie.
    """
    stmt = select(UserGroupModel).where(UserGroupModel.name == UserGroupEnum.USER)
    result = await db_session.execute(stmt)
    user_group = result.scalar_one_or_none()
    assert user_group is not None, "Default user group should exist."

    stmt_movie = select(MovieModel).limit(1)
    result = await db_session.execute(stmt_movie)
    movie_record = result.scalar_one_or_none()
    assert movie_record is not None, "Movie should exist in the database."

    user = UserModel.create(
        email="testuser@example.com",
        raw_password="StrongPassword123!",
        group_id=user_group.id,
    )
    user.is_active = True
    db_session.add(user)
    await db_session.commit()

    access_token = jwt_manager.create_access_token({"user_id": user.id})
    movie_id = movie_record.id
    user_id = user.id
    payload = {
        "content": "Comment content",
        "parent_id": 0
    }
    url = f"/api/v1/cinema/movies/{movie_id}/comments/"
    response = await client.post(
        url=url,
        headers={"Authorization": f"Bearer {access_token}"},
        json=payload,
    )

    assert response.status_code == 200, "User should receive 200."
    response_data = response.json()

    assert response_data["id"] is not None, "Id should not be none."
    assert response_data["created_at"] is not None, "Created_at field should not be none."
    assert response_data["updated_at"] is not None, "Updated_at field should not be none."
    assert "like_reaction" in response_data, "Like reaction field should exist in response"
    assert "dislike_reaction" in response_data, "Dislike reaction field should exist in response"
    assert response_data["content"] == payload["content"], "Comment content mismatch."
    assert response_data["parent_id"] == payload["parent_id"], "Parent comment id mismatch."
    assert response_data["user_id"] == user_id, "User ID mismatch."
    assert response_data["movie_id"] == movie_id, "Movie ID mismatch."

    stmt_comment = select(CommentModel).where(
        CommentModel.id == response_data["id"],
    )
    result = await db_session.execute(stmt_comment)
    comment_record = result.scalar_one_or_none()
    assert comment_record is not None, "Comment should exist in the database."

    assert response_data["id"] == comment_record.id, "Id should not be none."
    assert (
            datetime.datetime.fromisoformat(
                response_data["created_at"].replace("Z", "+00:00")
            ) == comment_record.created_at
    ), "Created_at field should not be none."
    assert (
            datetime.datetime.fromisoformat(
                response_data["updated_at"].replace("Z", "+00:00")
            ) == comment_record.updated_at
    ), "Updated_at field should not be none."
    assert response_data["content"] == comment_record.content, "Comment content mismatch."
    assert (
        response_data["parent_id"] == comment_record.parent_id
    ), "Parent comment id mismatch."
    assert response_data["user_id"] == comment_record.user_id, "User ID mismatch."
    assert response_data["movie_id"] == comment_record.movie_id, "Movie ID mismatch."


@pytest.mark.asyncio
async def test_create_comment_for_movie_returns_200_when_replying_to_existing_comment(
    client,
    db_session,
    jwt_manager,
    seed_user_groups,
    seed_database,
    settings
):
    """
    - Verify that an authenticated user can create a reply to an existing movie comment.
    - Verify that the data for the notification email is correct.
    """
    stmt = select(UserGroupModel).where(UserGroupModel.name == UserGroupEnum.USER)
    result = await db_session.execute(stmt)
    user_group = result.scalar_one_or_none()
    assert user_group is not None, "Default user group should exist."

    stmt_movie = select(MovieModel).limit(1)
    result = await db_session.execute(stmt_movie)
    movie_record = result.scalar_one_or_none()
    assert movie_record is not None, "Movie should exist in the database."

    current_user = UserModel.create(
        email="testcurrentuser@example.com",
        raw_password="StrongPassword123!",
        group_id=user_group.id,
    )
    current_user.is_active = True

    user = UserModel.create(
        email="testuser@example.com",
        raw_password="StrongPassword123!",
        group_id=user_group.id,
    )
    user.is_active = True
    db_session.add_all((current_user, user))
    await db_session.commit()

    parent_comment = CommentModel(
        user_id=user.id,
        movie_id=movie_record.id,
        content="Parent content",
    )
    db_session.add(parent_comment)
    await db_session.commit()

    movie_id = movie_record.id
    current_user_id = current_user.id

    access_token = jwt_manager.create_access_token({"user_id": current_user_id})

    payload = {
        "content": "Comment content",
        "parent_id": parent_comment.id
    }

    email_sender_mock = AsyncMock()
    app.dependency_overrides[get_accounts_email_notificator] = lambda: email_sender_mock

    url = f"/api/v1/cinema/movies/{movie_id}/comments/"
    response = await client.post(
        url=url,
        headers={"Authorization": f"Bearer {access_token}"},
        json=payload,
    )

    assert response.status_code == 200, "User should receive 200."
    response_data = response.json()

    assert response_data["id"] is not None, "Id should not be none."
    assert (
        response_data["created_at"] is not None
    ), "Created_at field should not be none."
    assert (
        response_data["updated_at"] is not None
    ), "Updated_at field should not be none."
    assert (
        "like_reaction" in response_data
    ), "Like reaction field should exist in response"
    assert (
        "dislike_reaction" in response_data
    ), "Dislike reaction field should exist in response"
    assert response_data["content"] == payload["content"], "Comment content mismatch."
    assert (
        response_data["parent_id"] == payload["parent_id"]
    ), "Parent comment id mismatch."
    assert response_data["user_id"] == current_user_id, "User ID mismatch."
    assert response_data["movie_id"] == movie_id, "Movie ID mismatch."

    expected_comment_link = f"{settings.BASE_URL}{settings.API_VERSION_PREFIX}/movies/comments/{parent_comment.id}"
    email_sender_mock.send_reply_comment_email.assert_awaited_once_with(
        email=user.email, comment_link=expected_comment_link, sender_user_email=current_user.email
    )


@pytest.mark.asyncio
async def test_create_comment_for_movie_returns_404_received_movie_id_not_found(
    client, db_session, jwt_manager, seed_user_groups,
):
    """
    Verify if a movie with the received ID not found, an HTTP 404 error is returned.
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
    not_existing_movie_id = 1
    user_id = user.id
    payload = {
        "content": "Comment content",
        "parent_id": 0
    }
    url = f"/api/v1/cinema/movies/{not_existing_movie_id}/comments/"
    response = await client.post(
        url=url,
        headers={"Authorization": f"Bearer {access_token}"},
        json=payload,
    )

    assert response.status_code == 404, "User should receive 404."
    assert response.json()["detail"] == "Movie with the given ID was not found."


@pytest.mark.asyncio
async def test_create_comment_for_movie_returns_404_parent_comment_not_found(
    client, db_session, jwt_manager, seed_user_groups, seed_database
):
    """
    Verify if a parent comment with the received ID not found, an HTTP 404 error is returned.
    """
    stmt = select(UserGroupModel).where(UserGroupModel.name == UserGroupEnum.USER)
    result = await db_session.execute(stmt)
    user_group = result.scalar_one_or_none()
    assert user_group is not None, "Default user group should exist."

    stmt_movie = select(MovieModel).limit(1)
    result = await db_session.execute(stmt_movie)
    movie_record = result.scalar_one_or_none()
    assert movie_record is not None, "Movie should exist in the database."

    user = UserModel.create(
        email="testuser@example.com",
        raw_password="StrongPassword123!",
        group_id=user_group.id,
    )
    user.is_active = True
    db_session.add(user)
    await db_session.commit()

    access_token = jwt_manager.create_access_token({"user_id": user.id})
    movie_id = movie_record.id
    payload = {
        "content": "Comment content",
        "parent_id": 1
    }
    url = f"/api/v1/cinema/movies/{movie_id}/comments/"
    response = await client.post(
        url=url,
        headers={"Authorization": f"Bearer {access_token}"},
        json=payload,
    )

    assert response.status_code == 404, "User should receive 404."
    assert response.json()["detail"] == "Parent comment with the given ID was not found."


@pytest.mark.asyncio
async def test_create_comment_for_movie_returns_500_commit_error(
    client, db_session, jwt_manager, seed_user_groups, seed_database
):
    """
    Validates that the endpoint returns a 500 status code and an appropriate error message.
    """
    stmt = select(UserGroupModel).where(UserGroupModel.name == UserGroupEnum.USER)
    result = await db_session.execute(stmt)
    user_group = result.scalar_one_or_none()
    assert user_group is not None, "Default user group should exist."

    stmt_movie = select(MovieModel).limit(1)
    result = await db_session.execute(stmt_movie)
    movie_record = result.scalar_one_or_none()
    assert movie_record is not None, "Movie should exist in the database."

    user = UserModel.create(
        email="testuser@example.com",
        raw_password="StrongPassword123!",
        group_id=user_group.id,
    )
    user.is_active = True
    db_session.add(user)
    await db_session.commit()

    access_token = jwt_manager.create_access_token({"user_id": user.id})
    movie_id = movie_record.id
    user_id = user.id
    payload = {
        "content": "Comment content",
        "parent_id": 0
    }
    url = f"/api/v1/cinema/movies/{movie_id}/comments/"
    with patch("routes.movies.AsyncSession.commit", side_effect=SQLAlchemyError):
        response = await client.post(
            url=url,
            json=payload,
            headers={"Authorization": f"Bearer {access_token}"},
        )

    assert (
        response.status_code == 500
    ), "Expected status code 500 for database commit error."
    assert (
        response.json()["detail"] == "An error occurred during comment creating.",
    ), "Unexpected error message for database commit error."

    stmt = select(CommentModel).where(
        CommentModel.user_id == user_id,
        CommentModel.movie_id == movie_id,
        CommentModel.parent_id == 0
    )
    result = await db_session.execute(stmt)
    comment = result.scalar_one_or_none()
    assert comment is None, "Comment should not exist in the database."
