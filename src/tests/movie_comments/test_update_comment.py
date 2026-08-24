import asyncio
from datetime import timedelta
from unittest.mock import patch

import pytest
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError

from src.models import CommentModel, UserGroupModel, MovieModel, UserModel, UserGroupEnum


@pytest.mark.asyncio
async def test_update_movie_comment_returns_401_when_not_authenticated(client):
    """
    Verify that access is denied when the user is not authenticated.
    """

    response = await client.patch("/api/v1/cinema/comments/10/")

    assert (
        response.status_code == 401
    ), "Expected status code 401 for an unauthenticated user."

    assert (
        response.json()["detail"] == "Not authenticated"
    ), "Unexpected error message for an unauthenticated user."


@pytest.mark.asyncio
async def test_update_movie_comment_returns_401_for_invalid_access_token(client):
    """
    Verify that users with an invalid access token cannot access the endpoint.
    """
    response = await client.patch(
        "/api/v1/cinema/comments/10/",
        headers={"Authorization": f"Bearer invalid_access_token"},
    )

    assert (
        response.status_code == 401
    ), "Expected status code 401 for an invalid access token."

    assert (
        response.json()["detail"] == "Invalid token."
    ), "Unexpected error message for an invalid token."


@pytest.mark.asyncio
async def test_update_movie_comment_returns_401_when_authenticated_user_does_not_exist(
    client, jwt_manager
):
    """
    Verify that access is denied when the user does not exist.
    """
    access_token = jwt_manager.create_access_token({"user_id": 17})

    response = await client.patch(
        "/api/v1/cinema/comments/10/",
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert (
        response.status_code == 401
    ), "Expected status code 401 when the user does not exist."

    assert (
        response.json()["detail"] == "User does not exist."
    ), "Unexpected error message for a nonexistent user."


@pytest.mark.asyncio
async def test_update_movie_comment_returns_401_for_expired_access_token(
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
        "/api/v1/cinema/comments/10/",
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert (
        response.status_code == 401
    ), "Expected status code 401 for token has expired."

    assert (
        response.json()["detail"] == "Token has expired."
    ), "Unexpected error message for token has expired."


@pytest.mark.asyncio
async def test_update_movie_comment_returns_403_when_user_is_not_comment_owner(
    client, db_session, jwt_manager, seed_user_groups, seed_database
):
    """
    Verify that an authenticated user cannot update another user's comment.
    """
    stmt = select(UserGroupModel).where(UserGroupModel.name == UserGroupEnum.USER)
    result = await db_session.execute(stmt)
    user_group = result.scalar_one_or_none()
    assert user_group is not None, "Default user group should exist."

    stmt = select(MovieModel)
    result = await db_session.execute(stmt)
    movie_record = result.scalars().first()
    assert movie_record is not None, "Movie should exist in the database."

    current_user = UserModel.create(
        email="test_current_user@example.com",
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

    comment = CommentModel(
        user_id=user.id,
        movie_id=movie_record.id,
        content=f"Test comment for movie with name: '{movie_record.name}'",
    )
    db_session.add(comment)

    await db_session.commit()

    access_token = jwt_manager.create_access_token({"user_id": current_user.id})
    payload = {"content": "Update content"}
    response = await client.patch(
        f"/api/v1/cinema/comments/{comment.id}/",
        headers={"Authorization": f"Bearer {access_token}"},
        json=payload,
    )

    assert (
        response.status_code == 403
    ), "Authenticated user should receive 403 Forbidden."
    assert response.json()["detail"] == "You cannot update this comment."


@pytest.mark.asyncio
async def test_update_movie_comment_returns_404_received_id_not_found(
    client, db_session, jwt_manager, seed_user_groups, seed_database
):
    """
    Verify if a comment with the received ID not found, an HTTP 404 error is returned.
    """
    stmt = select(UserGroupModel).where(UserGroupModel.name == UserGroupEnum.USER)
    result = await db_session.execute(stmt)
    user_group = result.scalar_one_or_none()
    assert user_group is not None, "Default user group should exist."

    stmt = select(MovieModel)
    result = await db_session.execute(stmt)
    movie_record = result.scalars().first()
    assert movie_record is not None, "Movie should exist in the database."

    current_user = UserModel.create(
        email="test_current_user@example.com",
        raw_password="StrongPassword123!",
        group_id=user_group.id,
    )
    current_user.is_active = True

    db_session.add(current_user)
    await db_session.commit()

    access_token = jwt_manager.create_access_token({"user_id": current_user.id})
    not_existing_comment_id = 1
    payload = {"content": "Update content"}
    response = await client.patch(
        f"/api/v1/cinema/comments/{not_existing_comment_id}/",
        headers={"Authorization": f"Bearer {access_token}"},
        json=payload,
    )

    assert (
        response.status_code == 404
    ), "Authenticated user should receive 404 Not found."
    assert response.json()["detail"] == "Comment with the given ID was not found."


@pytest.mark.asyncio
async def test_update_movie_comment_returns_200_success(
    client, db_session, jwt_manager, seed_user_groups, seed_database
):
    """
    Verify that an authenticated user can update own comment.
    """
    stmt = select(UserGroupModel).where(UserGroupModel.name == UserGroupEnum.USER)
    result = await db_session.execute(stmt)
    user_group = result.scalar_one_or_none()
    assert user_group is not None, "Default user group should exist."

    stmt = select(MovieModel)
    result = await db_session.execute(stmt)
    movie_record = result.scalars().first()
    assert movie_record is not None, "Movie should exist in the database."

    current_user = UserModel.create(
        email="test_current_user@example.com",
        raw_password="StrongPassword123!",
        group_id=user_group.id,
    )
    current_user.is_active = True

    db_session.add(current_user)
    await db_session.commit()

    comment_after = CommentModel(
        user_id=current_user.id,
        movie_id=movie_record.id,
        content=f"Test comment for movie with name: '{movie_record.name}'",
    )
    db_session.add(comment_after)

    await db_session.commit()

    access_token = jwt_manager.create_access_token({"user_id": current_user.id})
    payload = {"content": "Update content"}
    comment_after_id = comment_after.id
    comment_after_update_at = comment_after.updated_at

    await asyncio.sleep(2)
    response = await client.patch(
        f"/api/v1/cinema/comments/{comment_after_id}/",
        headers={"Authorization": f"Bearer {access_token}"},
        json=payload,
    )

    assert response.status_code == 200, "User should receive 200"
    response_data = response.json()
    assert response_data["content"] == payload["content"]

    db_session.expunge_all()

    stmt = select(CommentModel).where(CommentModel.id == comment_after.id)
    result = await db_session.execute(stmt)
    comment_before = result.scalar_one_or_none()
    assert comment_before is not None, "Comment should exist in the database."
    assert comment_before.content == payload["content"], "Content should match"
    assert comment_before.updated_at != comment_after_update_at, "Updated at field should not match"


@pytest.mark.asyncio
async def test_update_movie_comment_returns_500_commit_error(
    client, db_session, jwt_manager, seed_user_groups, seed_database
):
    """
    Validates that the endpoint returns a 500 status code and an appropriate error message.
    """
    stmt = select(UserGroupModel).where(UserGroupModel.name == UserGroupEnum.USER)
    result = await db_session.execute(stmt)
    user_group = result.scalar_one_or_none()
    assert user_group is not None, "Default user group should exist."

    stmt = select(MovieModel)
    result = await db_session.execute(stmt)
    movie_record = result.scalars().first()
    assert movie_record is not None, "Movie should exist in the database."

    current_user = UserModel.create(
        email="test_current_user@example.com",
        raw_password="StrongPassword123!",
        group_id=user_group.id,
    )
    current_user.is_active = True

    db_session.add(current_user)
    await db_session.commit()

    comment = CommentModel(
        user_id=current_user.id,
        movie_id=movie_record.id,
        content=f"Test comment for movie with name: '{movie_record.name}'",
    )
    db_session.add(comment)

    await db_session.commit()

    access_token = jwt_manager.create_access_token({"user_id": current_user.id})
    payload = {"content": "Update content"}

    with patch(
        "routes.movies.AsyncSession.commit",
        side_effect=SQLAlchemyError
    ):
        response = await client.patch(
            url=f"/api/v1/cinema/comments/{comment.id}/",
            json=payload,
            headers={"Authorization": f"Bearer {access_token}"},
        )
    assert response.status_code == 500, "Expected status code 500"
    assert (
        response.json()["detail"] == "An error occurred during comment updating."
    ), "Unexpected error message for SQLAlchemyError."
