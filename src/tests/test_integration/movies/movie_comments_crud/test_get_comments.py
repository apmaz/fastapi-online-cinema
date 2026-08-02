import random
from datetime import timedelta

import pytest
from sqlalchemy import select, func

from src.models import UserGroupModel, UserGroupEnum, MovieModel, UserModel, CommentModel


@pytest.mark.asyncio
async def test_get_movie_comments_list_returns_401_when_not_authenticated(client):
    """
    Verify that access is denied when the user is not authenticated.
    """
    response = await client.get("/api/v1/cinema/movies/1/comments/")

    assert (
        response.status_code == 401
    ), "Expected status code 401 for an unauthenticated user."

    assert (
        response.json()["detail"] == "Not authenticated"
    ), "Unexpected error message for an unauthenticated user."


@pytest.mark.asyncio
async def test_get_movie_comments_list_returns_401_for_invalid_access_token(client):
    """
    Verify that users with an invalid access token cannot access the endpoint.
    """
    response = await client.get(
        "/api/v1/cinema/movies/1/comments/",
        headers={"Authorization": f"Bearer invalid_access_token"},
    )

    assert (
        response.status_code == 401
    ), "Expected status code 401 for an invalid access token."

    assert (
        response.json()["detail"] == "Invalid token."
    ), "Unexpected error message for an invalid token."


@pytest.mark.asyncio
async def test_get_movie_comments_list_returns_401_when_authenticated_user_does_not_exist(
    client, jwt_manager
):
    """
    Verify that access is denied when the user does not exist.
    """
    access_token = jwt_manager.create_access_token({"user_id": 17})

    response = await client.get(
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
async def test_get_movie_comments_list_returns_401_for_expired_access_token(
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
async def test_get_movies_comments_list_returns_200_default_pagination_parameters(
    client, db_session, jwt_manager, seed_user_groups, seed_database
):
    """
    Test the `/movies/{movie_id}/comments/` endpoint with default pagination parameters.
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

    comment_count = 10
    for _ in range(comment_count):
        user_value = random.choice((current_user.id, user.id))
        movie_value = movie_record.id
        comment = CommentModel(
            user_id=user_value,
            movie_id=movie_value,
            content=f"Test comment for movie with name: '{movie_record.name}'"
        )
        db_session.add(comment)

    await db_session.commit()

    access_token = jwt_manager.create_access_token({"user_id": current_user.id})
    movie_record_id = movie_record.id
    response = await client.get(
        f"/api/v1/cinema/movies/{movie_record_id}/comments/",
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert response.status_code == 200, "Authenticated user should receive 200"
    response_data = response.json()

    assert (
        len(response_data["comments"]) == comment_count
    ), "Expected 10 comments in the response, but got a different count"

    assert (
        response_data["total_pages"] > 0
    ), "Expected total_pages > 0, but got a non-positive value"
    assert (
        response_data["total_items"] > 0
    ), "Expected total_items > 0, but got a non-positive value"

    assert (
        response_data["prev_page"] is None
    ), "Expected prev_page to be None on the first page, but got a value"

    if response_data["total_pages"] > 1:
        assert (
            response_data["next_page"] is not None
        ), "Expected next_page to be present when total_pages > 1, but got None"


@pytest.mark.asyncio
async def test_get_movies_comments_list_returns_200_with_custom_pagination_parameters(
    client, seed_database, db_session, jwt_manager, seed_user_groups
):
    """
    Test the `/movies/{movie_id}/comments/` endpoint with custom pagination parameters.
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

    comment_count = 10
    for _ in range(comment_count):
        user_value = random.choice((current_user.id, user.id))
        movie_value = movie_record.id
        comment = CommentModel(
            user_id=user_value,
            movie_id=movie_value,
            content=f"Test comment for movie with name: '{movie_record.name}'",
        )
        db_session.add(comment)

    await db_session.commit()

    page = 2
    per_page = 5

    access_token = jwt_manager.create_access_token({"user_id": current_user.id})
    movie_record_id = movie_record.id

    response = await client.get(
        f"/api/v1/cinema/movies/{movie_record_id}/comments/?page={page}&per_page={per_page}",
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert (
        response.status_code == 200
    ), f"Expected status code 200, but got {response.status_code}"

    response_data = response.json()

    assert (
        len(response_data["comments"]) == per_page
    ), f"Expected {per_page} comments in the response, but got {len(response_data['comments'])}"

    assert (
        response_data["total_pages"] > 0
    ), "Expected total_pages > 0, but got a non-positive value"
    assert (
        response_data["total_items"] > 0
    ), "Expected total_items > 0, but got a non-positive value"

    if page > 1:
        assert (
            response_data["prev_page"]
            == f"/cinema/movies/{movie_record_id}/comments/?page={page - 1}&per_page={per_page}"
        ), (
            f"Expected prev_page to be "
            f"'/cinema/movies/{movie_record_id}/comments/?page={page - 1}&per_page={per_page}', "
            f"but got {response_data['prev_page']}"
        )

    if page < response_data["total_pages"]:
        assert (
            response_data["next_page"]
            == f"/cinema/movies/{movie_record_id}/comments/?page={page + 1}&per_page={per_page}"
        ), (
            f"Expected next_page to be "
            f"'/cinema/movies/{movie_record_id}/comments/?page={page + 1}&per_page={per_page}', "
            f"but got {response_data['next_page']}"
        )
    else:
        assert (
            response_data["next_page"] is None
        ), "Expected next_page to be None on the last page, but got a value"


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "page, per_page, expected_detail",
    [
        (0, 10, "Input should be greater than or equal to 1"),
        (1, 0, "Input should be greater than or equal to 1"),
        (0, 0, "Input should be greater than or equal to 1"),
    ],
)
async def test_get_movies_comments_list_returns_422_with_invalid_page_and_per_page(
    client,
    page,
    per_page,
    expected_detail,
    seed_database,
    db_session,
    jwt_manager,
    seed_user_groups,
):
    """
    Test the `/movies/{movie_id}/comments/` endpoint with invalid `page` and `per_page` parameters.
    """
    stmt = select(UserGroupModel).where(UserGroupModel.name == UserGroupEnum.USER)
    result = await db_session.execute(stmt)
    user_group = result.scalar_one_or_none()
    assert user_group is not None, "Default user group should exist."

    stmt = select(MovieModel)
    result = await db_session.execute(stmt)
    movie_record = result.scalars().first()
    assert movie_record is not None, "Movie should exist in the database."

    user = UserModel.create(
        email="testuser@example.com",
        raw_password="StrongPassword123!",
        group_id=user_group.id,
    )
    user.is_active = True

    db_session.add_all((movie_record, user))
    await db_session.commit()

    access_token = jwt_manager.create_access_token({"user_id": user.id})
    movie_record_id = movie_record.id

    response = await client.get(
        f"/api/v1/cinema/movies/{movie_record_id}/comments/?page={page}&per_page={per_page}",
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert (
        response.status_code == 422
    ), f"Expected status code 422 for invalid parameters, but got {response.status_code}"

    response_data = response.json()

    assert (
        "detail" in response_data
    ), "Expected 'detail' in the response, but it was missing"

    assert any(
        expected_detail in error["msg"] for error in response_data["detail"]
    ), f"Expected error message '{expected_detail}' in the response details, but got {response_data['detail']}"


@pytest.mark.asyncio
async def test_get_movies_comments_list_returns_200_with_per_page_maximum_allowed_value(
    client, seed_database, db_session, jwt_manager, seed_user_groups
):
    """
    Test the `/movies/{movie_id}/comments/` endpoint with the maximum allowed `per_page` value.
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

    comment_count = 22
    for _ in range(comment_count):
        user_value = random.choice((current_user.id, user.id))
        movie_value = movie_record.id
        comment = CommentModel(
            user_id=user_value,
            movie_id=movie_value,
            content=f"Test comment for movie with name: '{movie_record.name}'",
        )
        db_session.add(comment)

    await db_session.commit()

    access_token = jwt_manager.create_access_token({"user_id": current_user.id})
    movie_record_id = movie_record.id

    response = await client.get(
        f"/api/v1/cinema/movies/{movie_record_id}/comments/?page=1&per_page=20",
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert (
        response.status_code == 200
    ), f"Expected status code 200, but got {response.status_code}"

    response_data = response.json()

    assert "comments" in response_data, "Response missing 'comments' field."
    assert (
        len(response_data["comments"]) <= 20
    ), f"Expected at most 20 commetns, but got {len(response_data['comments'])}"


@pytest.mark.asyncio
async def test_get_movies_comments_list_returns_200_with_pagination(
    client, db_session, seed_database, jwt_manager, seed_user_groups
):
    """
    Test the `/movies/{movie_id}/comments/` endpoint with pagination parameters.

    Verifies the following:
    - The response status code is 200.
    - Total items and total pages match the expected values from the database.
    - The comments returned match the expected comments for the given page and per_page.
    - The `prev_page` and `next_page` links are correct.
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

    comment_count = 20
    for _ in range(comment_count):
        user_value = random.choice((current_user.id, user.id))
        movie_value = movie_record.id
        comment = CommentModel(
            user_id=user_value,
            movie_id=movie_value,
            content=f"Test comment for movie with name: '{movie_record.name}'",
        )
        db_session.add(comment)

    await db_session.commit()

    page = 2
    per_page = 5
    offset = (page - 1) * per_page

    access_token = jwt_manager.create_access_token({"user_id": current_user.id})
    movie_record_id = movie_record.id

    response = await client.get(
        f"/api/v1/cinema/movies/{movie_record_id}/comments/?page={page}&per_page={per_page}",
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert (
        response.status_code == 200
    ), f"Expected status code 200, but got {response.status_code}"

    response_data = response.json()

    count_stmt = select(func.count(CommentModel.id)).where(CommentModel.movie_id == movie_record_id)
    count_result = await db_session.execute(count_stmt)
    total_items = count_result.scalar_one()

    total_pages = (total_items + per_page - 1) // per_page

    assert response_data["total_items"] == total_items, "Total items mismatch."
    assert response_data["total_pages"] == total_pages, "Total pages mismatch."

    stmt = (
        select(CommentModel)
        .where(CommentModel.movie_id == movie_record_id)
        .order_by(CommentModel.id.asc()).offset(offset)
        .limit(per_page)
    )
    result = await db_session.execute(stmt)
    expected_comments = result.scalars().all()

    expected_comments_ids = [comment.id for comment in expected_comments]
    returned_comments_ids = [comment["id"] for comment in response_data["comments"]]

    assert expected_comments_ids == returned_comments_ids, "Comments on the page mismatch."

    expected_prev_page = (
        f"/cinema/movies/{movie_record_id}/comments/?page={page - 1}&per_page={per_page}" if page > 1 else None
    )
    expected_next_page = (
        f"/cinema/movies/{movie_record_id}/comments/?page={page + 1}&per_page={per_page}"
        if page < total_pages
        else None
    )

    assert (
        response_data["prev_page"] == expected_prev_page
    ), "Previous page link mismatch."
    assert response_data["next_page"] == expected_next_page, "Next page link mismatch."


@pytest.mark.asyncio
async def test_get_movies_comments_list_returns_200_fields_match_schema(
    client, db_session, seed_database, seed_user_groups, jwt_manager
):
    """
    Test that each comments in the response matches the fields defined in `CommentDetailSchema`.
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

    comment_count = 10
    for _ in range(comment_count):
        user_value = random.choice((current_user.id, user.id))
        movie_value = movie_record.id
        comment = CommentModel(
            user_id=user_value,
            movie_id=movie_value,
            content=f"Test comment for movie with name: '{movie_record.name}'",
        )
        db_session.add(comment)

    await db_session.commit()

    access_token = jwt_manager.create_access_token({"user_id": current_user.id})
    movie_record_id = movie_record.id

    response = await client.get(
        f"/api/v1/cinema/movies/{movie_record_id}/comments/?page=1&per_page=10",
        headers={"Authorization": f"Bearer {access_token}"},
    )
    assert (
        response.status_code == 200
    ), f"Expected status code 200, but got {response.status_code}"

    response_data = response.json()

    assert "comments" in response_data, "Response missing 'comments' field."

    expected_fields = {
        "id",
        "content",
        "user_id",
        "movie_id",
        "created_at",
        "updated_at",
        "parent_id",
        "like_reaction",
        "dislike_reaction",
    }

    for comment in response_data["comments"]:
        assert set(comment.keys()) == expected_fields, (
            f"Comment fields do not match schema. "
            f"Expected: {expected_fields}, but got: {set(comment.keys())}"
        )
