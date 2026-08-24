from datetime import timedelta
from unittest.mock import patch, AsyncMock

import pytest
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError

from src.config import get_accounts_email_notificator
from src.main import app
from src.models import (
    UserGroupModel,
    UserGroupEnum,
    UserModel,
    MovieModel,
    ReactionEnum,
    CommentReactionModel,
    CommentModel
)

@pytest.mark.asyncio
async def test_movie_comment_reaction_returns_401_when_not_authenticated(client):
    """
    Verify that access is denied when the user is not authenticated.
    """

    response = await client.post("/api/v1/cinema/comments/1/reactions/")

    assert (
        response.status_code == 401
    ), "Expected status code 401 for an unauthenticated user."

    assert (
        response.json()["detail"] == "Not authenticated"
    ), "Unexpected error message for an unauthenticated user."


@pytest.mark.asyncio
async def test_movie_comment_reaction_returns_401_for_invalid_access_token(client):
    """
    Verify that users with an invalid access token cannot access the endpoint.
    """
    response = await client.post(
        "/api/v1/cinema/comments/1/reactions/",
        headers={"Authorization": f"Bearer invalid_access_token"},
    )

    assert (
        response.status_code == 401
    ), "Expected status code 401 for an invalid access token."

    assert (
        response.json()["detail"] == "Invalid token."
    ), "Unexpected error message for an invalid token."


@pytest.mark.asyncio
async def test_movie_comment_reaction_returns_401_when_authenticated_user_does_not_exist(
    client, jwt_manager
):
    """
    Verify that access is denied when the user does not exist.
    """
    access_token = jwt_manager.create_access_token({"user_id": 17})

    response = await client.post(
        "/api/v1/cinema/comments/1/reactions/",
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert (
        response.status_code == 401
    ), "Expected status code 401 when the user does not exist."

    assert (
        response.json()["detail"] == "User does not exist."
    ), "Unexpected error message for a nonexistent user."


@pytest.mark.asyncio
async def test_movie_comment_reaction_returns_401_for_expired_access_token(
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
        "/api/v1/cinema/comments/1/reactions/",
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert (
        response.status_code == 401
    ), "Expected status code 401 for token has expired."

    assert (
        response.json()["detail"] == "Token has expired."
    ), "Unexpected error message for token has expired."


@pytest.mark.asyncio
async def test_create_movie_reaction_returns_200_for_authenticated_user_success(
    client,
    db_session,
    jwt_manager,
    seed_user_groups,
    seed_database,
    settings
):
    """
    - Verify that an authenticated user can create a reaction for comment.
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

    comment = CommentModel(
        user_id=user.id,
        movie_id=movie_record.id,
        content=f"Test comment for {movie_record.name}"
    )
    db_session.add(comment)
    await db_session.commit()

    access_token = jwt_manager.create_access_token({"user_id": current_user.id})
    comment_id = comment.id
    reaction_value = ReactionEnum.LIKE.value

    email_sender_mock = AsyncMock()
    app.dependency_overrides[get_accounts_email_notificator] = lambda: email_sender_mock

    url = f"/api/v1/cinema/comments/{comment_id}/reactions/"
    response = await client.post(
        url=url,
        headers={"Authorization": f"Bearer {access_token}"},
        params={"reaction_value": reaction_value},
    )

    assert response.status_code == 200, "User should receive 200."
    response_data = response.json()

    assert response_data["id"] is not None, "Id should not be none."
    assert response_data["user_id"] == current_user.id, "User ID mismatch with value in the response."
    assert response_data["comment_id"] == comment_id, "Movie ID mismatch with value in the response."
    assert response_data["value"] == reaction_value, "Reaction value mismatch with value in the response."

    stmt_reaction = select(CommentReactionModel).where(
        CommentReactionModel.comment_id == comment_id,
        CommentReactionModel.id == response_data["id"]
    )
    result = await db_session.execute(stmt_reaction)
    reaction_record = result.scalar_one_or_none()
    assert reaction_record is not None, "Reaction should exist in the database."

    assert reaction_record.user_id == current_user.id, "User ID mismatch with value in the database."
    assert reaction_record.comment_id == comment_id, "Comment ID mismatch with value in the database."
    assert reaction_record.value == reaction_value, "Reaction value mismatch with value in the database."

    expected_comment_link = (
            f"{settings.BASE_URL}{settings.API_VERSION_PREFIX}/comments/{comment.id}"
        )
    email_sender_mock.send_like_comment_email.assert_awaited_once_with(
        email=user.email,
        comment_link=expected_comment_link,
        sender_user_email=current_user.email,
    )


@pytest.mark.asyncio
async def test_update_movie_comment_reaction_returns_200_for_authenticated_user_success(
    client, db_session, jwt_manager, seed_user_groups, seed_database
):
    """
    Verify that an authenticated user can update the comment a reaction value.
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

    comment = CommentModel(
        user_id=user.id,
        movie_id=movie_record.id,
        content=f"Test comment for {movie_record.name}",
    )
    db_session.add(comment)
    await db_session.commit()

    comment_reaction = CommentReactionModel(
        comment_id=comment.id,
        user_id=current_user.id,
        value=ReactionEnum.LIKE,
    )
    db_session.add(comment_reaction)
    await db_session.commit()

    access_token = jwt_manager.create_access_token({"user_id": current_user.id})
    comment_reaction_id = comment_reaction.id
    comment_id = comment.id
    current_user_id = current_user.id
    reaction_value = ReactionEnum.DISLIKE.value
    url = f"/api/v1/cinema/comments/{comment_id}/reactions/"

    response = await client.post(
        url=url,
        headers={"Authorization": f"Bearer {access_token}"},
        params={"reaction_value": reaction_value},
    )

    assert response.status_code == 200, "User should receive 200."
    response_data = response.json()

    assert response_data["id"] == comment_reaction_id, "ID mismatch with value in the response."
    assert response_data["user_id"] == current_user.id, "User ID mismatch with value in the response."
    assert response_data["comment_id"] == comment_id, "Comment ID mismatch with value in the response."
    assert response_data["value"] == reaction_value, "Reaction value mismatch with value in the response."

    db_session.expire_all()

    stmt_reaction = select(CommentReactionModel).where(
        CommentReactionModel.comment_id == comment_id,
        CommentReactionModel.id == comment_reaction_id,
    )
    result = await db_session.execute(stmt_reaction)
    reaction_record = result.scalar_one_or_none()

    assert reaction_record is not None, "Reaction should exist in the database."

    assert reaction_record.id == comment_reaction_id, "ID mismatch with value in the database."
    assert reaction_record.user_id == current_user_id, "User ID mismatch with value in the database."
    assert reaction_record.comment_id == comment_id, "Comment ID mismatch with value in the database."
    assert reaction_record.value == ReactionEnum.DISLIKE, "Reaction value mismatch with value in the database."


@pytest.mark.asyncio
async def test_delete_movie_comment_reaction_returns_200_for_authenticated_user_success(
    client, db_session, jwt_manager, seed_user_groups, seed_database
):
    """
    Verify that an authenticated user can delete the movie comment's reaction.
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

    comment = CommentModel(
        user_id=user.id,
        movie_id=movie_record.id,
        content=f"Test comment for {movie_record.name}",
    )
    db_session.add(comment)
    await db_session.commit()

    comment_reaction = CommentReactionModel(
        comment_id=comment.id,
        user_id=current_user.id,
        value=ReactionEnum.LIKE,
    )
    db_session.add(comment_reaction)
    await db_session.commit()

    access_token = jwt_manager.create_access_token({"user_id": current_user.id})
    comment_reaction_id = comment_reaction.id
    comment_id = comment.id
    reaction_value = ReactionEnum.LIKE.value
    url = f"/api/v1/cinema/comments/{comment_id}/reactions/"
    response = await client.post(
        url=url,
        headers={"Authorization": f"Bearer {access_token}"},
        params={"reaction_value": reaction_value},
    )

    assert response.status_code == 200, "User should receive 200."
    response_data = response.json()

    assert response_data["message"] == "Reaction to a comment was successfully deleted."

    stmt_reaction = select(CommentReactionModel).where(
        CommentReactionModel.comment_id == comment_id,
        CommentReactionModel.id == comment_reaction_id,
    )
    result = await db_session.execute(stmt_reaction)
    reaction_record = result.scalar_one_or_none()

    assert reaction_record is None, "Reaction should not exist in the database."

@pytest.mark.asyncio
async def test_movie_comment_reaction_returns_404_received_comment_id_not_found(
    client, db_session, jwt_manager, seed_user_groups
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
    not_existing_comment_id = 17
    reaction_value = ReactionEnum.LIKE.value
    url = f"/api/v1/cinema/comments/{not_existing_comment_id}/reactions/"
    response = await client.post(
        url=url,
        headers={"Authorization": f"Bearer {access_token}"},
        params={"reaction_value": reaction_value},
    )

    assert response.status_code == 404, "User should receive 404"
    assert response.json()["detail"] == "Comment with the given ID was not found."


@pytest.mark.asyncio
async def test_movie_comment_reaction_returns_500_commit_error(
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

    comment = CommentModel(
        user_id=user.id,
        movie_id=movie_record.id,
        content=f"Test comment for {movie_record.name}",
    )
    db_session.add(comment)
    await db_session.commit()

    access_token = jwt_manager.create_access_token({"user_id": current_user.id})
    user_id = current_user.id
    comment_id = comment.id
    reaction_value = ReactionEnum.LIKE.value
    url = f"/api/v1/cinema/comments/{comment_id}/reactions/"

    with patch("routes.movies.AsyncSession.commit", side_effect=SQLAlchemyError):
        response = await client.post(
            url=url, params={"reaction_value": reaction_value}, headers={"Authorization": f"Bearer {access_token}"}
        )

    assert (
        response.status_code == 500
    ), "Expected status code 500 for database commit error."
    assert (
        response.json()["detail"] == "An error occurred during reaction creating."
    ), "Unexpected error message for database commit error."

    stmt = select(CommentReactionModel).where(CommentReactionModel.user_id == user_id)
    result = await db_session.execute(stmt)
    reaction = result.scalar_one_or_none()
    assert reaction is None, "Reaction should not exist in the database."
