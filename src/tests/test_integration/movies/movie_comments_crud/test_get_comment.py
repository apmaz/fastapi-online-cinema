import datetime
from datetime import timedelta

import pytest
from sqlalchemy import select

from src.models import (
    UserGroupModel,
    UserGroupEnum,
    MovieModel,
    UserModel,
    CommentModel,
    CommentReactionModel,
    ReactionEnum,
)

@pytest.mark.asyncio
async def test_get_movie_comment_by_id_returns_401_when_not_authenticated(client):
    """
    Verify that access is denied when the user is not authenticated.
    """
    response = await client.get("/api/v1/cinema/comments/10/")

    assert (
        response.status_code == 401
    ), "Expected status code 401 for an unauthenticated user."

    assert (
        response.json()["detail"] == "Not authenticated"
    ), "Unexpected error message for an unauthenticated user."


@pytest.mark.asyncio
async def test_get_movie_comment_by_id_returns_401_for_invalid_access_token(client):
    """
    Verify that users with an invalid access token cannot access the endpoint.
    """
    response = await client.get(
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
async def test_get_movie_comment_by_id_returns_401_when_authenticated_user_does_not_exist(
    client, jwt_manager
):
    """
    Verify that access is denied when the user does not exist.
    """
    access_token = jwt_manager.create_access_token({"user_id": 17})

    response = await client.get(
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
async def test_get_movie_comment_by_id_returns_401_for_expired_access_token(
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
async def test_get_movie_comment_by_id_returns_200_success(
    client, db_session, jwt_manager, seed_user_groups, seed_database
):
    """
    Verify that an authenticated user can access the endpoint and retrieve a comment by ID.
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

    movie_record_id = movie_record.id
    user_id = user.id

    comment = CommentModel(
        user_id=user_id,
        movie_id=movie_record_id,
        content=f"Test comment for movie with name: '{movie_record.name}'",
    )
    db_session.add(comment)

    await db_session.commit()

    access_token = jwt_manager.create_access_token({"user_id": current_user.id})
    comment_id = comment.id

    response = await client.get(
        f"/api/v1/cinema/comments/{comment_id}/",
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert response.status_code == 200, "Authenticated user should receive 200"
    response_data = response.json()

    stmt = (
        select(CommentModel)
        .where(CommentModel.id == comment_id)
    )
    result = await db_session.execute(stmt)
    comment_record = result.scalars().first()

    assert comment is not None, "Comment should exist in the database."

    fields = {
        "id",
        "content",
        "user_id",
        "movie_id",
        "parent_id",
    }

    for field in fields:
        assert response_data[field] == getattr(
            comment, field
        ), f"Comment {field} should match."

    assert (
            datetime.datetime.fromisoformat(
                response_data["created_at"].replace("Z", "+00:00")
            ) == getattr(comment_record, "created_at")
    )
    assert (
            datetime.datetime.fromisoformat(
                response_data["updated_at"].replace("Z", "+00:00")
            ) == getattr(comment_record, "updated_at")
    )

    assert (
        "like_reaction" in response_data
    ), "Like reaction field should be in response data"
    assert (
        "dislike_reaction" in response_data
    ), "Dislike reaction field should be in response data"


@pytest.mark.asyncio
async def test_get_movie_comment_by_id_returns_404_received_id_not_found(
    client, db_session, jwt_manager, seed_user_groups
):
    """
    Verify if a comment with the received ID not found, an HTTP 404 error is returned.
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

    not_existing_comment_id = 17
    access_token = jwt_manager.create_access_token({"user_id": user.id})
    url = f"/api/v1/cinema/comments/{not_existing_comment_id}/"
    response = await client.get(
        url=url,
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert response.status_code == 404, "User should receive 404"
    assert response.json()["detail"] == "Comment with the given ID was not found."


@pytest.mark.asyncio
async def test_get_movie_comment_by_id_returns_like_and_dislike_counts(
    client, db_session, jwt_manager, seed_user_groups, seed_database
):
    """
    Verify that the response contains the correct like and dislike reaction counts.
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

    like_reaction = CommentReactionModel(
        user_id=current_user.id,
        comment_id=comment.id,
        value=ReactionEnum.LIKE
    )
    dislike_reaction = CommentReactionModel(
        user_id=user.id,
        comment_id=comment.id,
        value=ReactionEnum.DISLIKE
    )
    db_session.add_all((like_reaction, dislike_reaction))
    await db_session.commit()

    access_token = jwt_manager.create_access_token({"user_id": current_user.id})

    response = await client.get(
        f"/api/v1/cinema/comments/{comment.id}/",
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert response.status_code == 200, "Authenticated user should receive 200"
    response_data = response.json()

    assert response_data["like_reaction"] == 1, "Like reaction value should be equal 1 in response data"
    assert response_data["dislike_reaction"] == 1, "Dislike reaction value should be equal 1 in response data"
