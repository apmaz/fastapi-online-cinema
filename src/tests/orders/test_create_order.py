import datetime
from datetime import timedelta
from decimal import Decimal
from unittest.mock import patch, AsyncMock

import pytest
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import selectinload

from src.config import get_accounts_email_notificator
from src.main import app
from src.models import (
    UserGroupModel,
    UserGroupEnum,
    MovieModel,
    UserModel,
    CartModel,
    CartItemModel,
    OrderModel,
    StatusOrderEnum,
    OrderItemModel
)


@pytest.mark.asyncio
async def test_create_order_returns_401_when_not_authenticated(client):
    """
    Verify that access is denied when the user is not authenticated.
    """

    response = await client.post("/api/v1/cinema/orders/")

    assert (
        response.status_code == 401
    ), "Expected status code 401 for an unauthenticated user."

    assert (
        response.json()["detail"] == "Not authenticated"
    ), "Unexpected error message for an unauthenticated user."


@pytest.mark.asyncio
async def test_create_order_returns_401_for_invalid_access_token(client):
    """
    Verify that users with an invalid access token cannot access the endpoint.
    """
    response = await client.post(
        "/api/v1/cinema/orders/",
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
async def test_create_order_returns_401_when_authenticated_user_does_not_exist(
    client, jwt_manager
):
    """
    Verify that access is denied when the user does not exist.
    """
    access_token = jwt_manager.create_access_token({"user_id": 17})

    response = await client.post(
        "/api/v1/cinema/orders/",
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert (
        response.status_code == 401
    ), "Expected status code 401 when the user does not exist."

    assert (
        response.json()["detail"] == "User does not exist."
    ), "Unexpected error message for a nonexistent user."


@pytest.mark.asyncio
async def test_create_order_returns_401_for_expired_access_token(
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
        "/api/v1/cinema/orders/",
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert (
        response.status_code == 401
    ), "Expected status code 401 for token has expired."

    assert (
        response.json()["detail"] == "Token has expired."
    ), "Unexpected error message for token has expired."


@pytest.mark.asyncio
async def test_create_order_returns_404_if_users_cart_is_empty(
    client, db_session, jwt_manager, seed_user_groups, seed_database
):
    """
    Verify that the endpoint returns a 404 error if the user's cart is empty.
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

    cart = CartModel(user_id=user.id)
    db_session.add(cart)
    await db_session.commit()

    access_token = jwt_manager.create_access_token({"user_id": user.id})

    response = await client.post(
        url="/api/v1/cinema/orders/",
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert response.status_code == 404, "User should receive 404."
    assert response.json()["detail"] == "No cart movies found", "Unexpected error message"


@pytest.mark.asyncio
async def test_create_order_returns_400_when_cart_movies_not_exist(
    client, db_session, jwt_manager, seed_user_groups, settings
):
    """
    Verify that the endpoint returns a 400 error when the user's cart contains non-existent movies.
    Verify that the data for the notification email is correct.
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

    cart = CartModel(user_id=user.id)
    db_session.add(cart)
    await db_session.commit()

    cart_item_1= CartItemModel(cart_id=cart.id, movie_id=1)
    cart_item_2= CartItemModel(cart_id=cart.id, movie_id=2)
    db_session.add_all((cart_item_1, cart_item_2))
    await db_session.commit()

    access_token = jwt_manager.create_access_token({"user_id": user.id})

    email_sender_mock = AsyncMock()
    app.dependency_overrides[get_accounts_email_notificator] = lambda: email_sender_mock

    response = await client.post(
        url="/api/v1/cinema/orders/",
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert response.status_code == 400, "User should receive 400."
    response_data = response.json()
    assert response_data["detail"]["message"] == "No available movies found", "Unexpected error message"
    expected_not_exist_movie_ids = [
        cart_item_1.movie_id,
        cart_item_2.movie_id,
    ]

    actual_not_exist_movie_ids = response_data["detail"]['not_exist_movies_IDs']
    assert (
            set(expected_not_exist_movie_ids) == set(actual_not_exist_movie_ids)
    ), "Expected and actual value should be equal"
    assert response_data["detail"]['paid_movies_IDs'] == [], "Paid movies should be empty"
    assert response_data["detail"]['pending_movies_IDs'] == [], "Pending movies should be empty"

    expected_movies_id_dict = {
        'not_exist_movies_IDs': [cart_item_1.movie_id, cart_item_2.movie_id],
        'paid_movies_IDs': [],
        'pending_movies_IDs': []
    }
    email_sender_mock.notify_item_remove_from_order.assert_awaited_once_with(
    email=user.email,
    movies_id=expected_movies_id_dict,
    )


@pytest.mark.asyncio
async def test_create_order_returns_400_when_cart_movies_already_paid(
    client, db_session, jwt_manager, seed_user_groups, seed_database, settings
):
    """
    Verify that the endpoint returns a 400 error when the user's cart contains paid movies.
    Verify that the data for the notification email is correct.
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

    stmt_movie = select(MovieModel).limit(1)
    result = await db_session.execute(stmt_movie)
    movie_record = result.scalar_one_or_none()
    assert movie_record is not None, "Movie should exist in the database."

    cart = CartModel(user_id=user.id)
    db_session.add(cart)
    await db_session.commit()

    paid_order = OrderModel(user_id=user.id, status=StatusOrderEnum.PAID, total_amount=movie_record.price)
    db_session.add(paid_order)
    await db_session.commit()

    paid_order_item = OrderItemModel(movie_id=movie_record.id, order_id=paid_order.id, price_at_order=movie_record.price)
    db_session.add(paid_order_item)
    await db_session.commit()

    cart_item = CartItemModel(cart_id=cart.id, movie_id=movie_record.id)
    db_session.add(cart_item)
    await db_session.commit()

    access_token = jwt_manager.create_access_token({"user_id": user.id})

    email_sender_mock = AsyncMock()
    app.dependency_overrides[get_accounts_email_notificator] = lambda: email_sender_mock

    response = await client.post(
        url="/api/v1/cinema/orders/",
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert response.status_code == 400, "User should receive 400."
    response_data = response.json()
    assert response_data["detail"]["message"] == "No available movies found", "Unexpected error message"
    expected_paid_movies_ids = [cart_item.movie_id]
    actual_paid_movies_ids = response_data["detail"]['paid_movies_IDs']
    assert expected_paid_movies_ids == actual_paid_movies_ids, "Expected and actual value should be equal"
    assert response_data["detail"]['not_exist_movies_IDs'] == [], "Not exist movies should be empty"
    assert response_data["detail"]['pending_movies_IDs'] == [], "Pending movies should be empty"

    expected_movies_id_dict = {
        "not_exist_movies_IDs": [],
        "paid_movies_IDs": [movie_record.id],
        "pending_movies_IDs": [],
    }
    email_sender_mock.notify_item_remove_from_order.assert_awaited_once_with(
        email=user.email,
        movies_id=expected_movies_id_dict,
    )


@pytest.mark.asyncio
async def test_create_order_returns_400_when_cart_movies_are_pending(
    client, db_session, jwt_manager, seed_user_groups, seed_database, settings
):
    """
    Verify that the endpoint returns a 400 error when the user's cart contains movies with pending orders.
    Verify that the data for the notification email is correct.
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

    stmt_movie = select(MovieModel).limit(1)
    result = await db_session.execute(stmt_movie)
    movie_record = result.scalar_one_or_none()
    assert movie_record is not None, "Movie should exist in the database."

    cart = CartModel(user_id=user.id)
    db_session.add(cart)
    await db_session.commit()

    pending_order = OrderModel(user_id=user.id, status=StatusOrderEnum.PENDING, total_amount=movie_record.price)
    db_session.add(pending_order)
    await db_session.commit()

    paid_order_item = OrderItemModel(movie_id=movie_record.id, order_id=pending_order.id, price_at_order=movie_record.price)
    db_session.add(paid_order_item)
    await db_session.commit()

    cart_item = CartItemModel(cart_id=cart.id, movie_id=movie_record.id)
    db_session.add(cart_item)
    await db_session.commit()

    access_token = jwt_manager.create_access_token({"user_id": user.id})

    email_sender_mock = AsyncMock()
    app.dependency_overrides[get_accounts_email_notificator] = lambda: email_sender_mock

    response = await client.post(
        url="/api/v1/cinema/orders/",
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert response.status_code == 400, "User should receive 400."
    response_data = response.json()
    assert response_data["detail"]["message"] == "No available movies found", "Unexpected error message"
    expected_pending_movies_ids = [cart_item.movie_id]
    actual_pending_movies_ids = response_data["detail"]['pending_movies_IDs']
    assert expected_pending_movies_ids == actual_pending_movies_ids, "Expected and actual value should be equal"
    assert response_data["detail"]['not_exist_movies_IDs'] == [], "Not exist movies should be empty"
    assert response_data["detail"]['paid_movies_IDs'] == [], "Paid movies should be empty"

    expected_movies_id_dict = {
        "not_exist_movies_IDs": [],
        "paid_movies_IDs": [],
        "pending_movies_IDs": [movie_record.id],
    }
    email_sender_mock.notify_item_remove_from_order.assert_awaited_once_with(
        email=user.email,
        movies_id=expected_movies_id_dict,
    )


@pytest.mark.asyncio
async def test_create_order_returns_200_success(
    client, db_session, jwt_manager, seed_user_groups, seed_database,
):
    """
    Verify that the endpoint returns HTTP 200 and creates an order successfully.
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

    stmt_movie = select(MovieModel).limit(3)
    result = await db_session.execute(stmt_movie)
    movies_record = result.scalars().all()
    assert movies_record, "Movies should exist in the database."

    cart = CartModel(user_id=user.id)
    db_session.add(cart)
    await db_session.commit()

    order_price = [movie.price for movie in movies_record]
    movies = {movie.id: movie.price for movie in movies_record}

    for movie in movies_record:
        cart_item = CartItemModel(cart_id=cart.id, movie_id=movie.id)
        db_session.add(cart_item)

    await db_session.commit()

    access_token = jwt_manager.create_access_token({"user_id": user.id})

    response = await client.post(
        url="/api/v1/cinema/orders/",
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert response.status_code == 200, "User should receive 200."
    response_data = response.json()

    assert response_data["user_id"] == user.id, "User id should match"
    assert response_data["created_at"] is not None, "Created_at field should not be none."
    assert response_data["status"] == StatusOrderEnum.PENDING, "Order status should match"
    assert Decimal(response_data["total_amount"]) == Decimal(sum(order_price)), "Total amount should be the same."
    assert len(response_data["order_items"]) == len(movies_record), "Length order items should be the same."

    for item in response_data["order_items"]:
        expected_price = movies[item["movie_id"]]

        assert Decimal(item["price_at_order"]) == Decimal(expected_price), "Price at order should be the same."
        assert item["order_id"] == response_data["order_id"], "Order_id should be the same."

    stmt = (
        select(OrderModel)
        .options(selectinload(OrderModel.order_items))
        .where(OrderModel.id == response_data["order_id"])
    )
    result = await db_session.execute(stmt)
    order_record = result.scalar_one_or_none()

    assert order_record is not None, "Order should exist in the database."
    assert response_data["user_id"] == order_record.user_id, "User id should match"
    assert(
        datetime.datetime.fromisoformat(response_data["created_at"].replace("Z", "+00:00"))
        == order_record.created_at, "Created_at field should match."
    )
    assert response_data["status"] == order_record.status, "Order status should match"
    assert Decimal(response_data["total_amount"]) == Decimal(order_record.total_amount), "Total amount should be the same."
    assert len(response_data["order_items"]) == len(order_record.order_items), "Length order items should be the same."

    db_order_items = {item.movie_id: item for item in order_record.order_items}

    for item in response_data["order_items"]:
        db_item = db_order_items[item["movie_id"]]

        assert item["id"] == db_item.id, "Id should match"
        assert item["order_id"] == db_item.order_id, "Order_id should match"
        assert item["movie_id"] == db_item.movie_id, "Movie id should match"
        assert Decimal(item["price_at_order"]) == db_item.price_at_order, "Price at order should be the same."


@pytest.mark.asyncio
async def test_create_order_sends_notification_when_available_and_unavailable_movies_exist(
    client, db_session, jwt_manager, seed_user_groups, seed_database, settings
):
    """
    Verify that the data for the notification email is correct when exist available and unavailable movies.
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

    stmt_movie = select(MovieModel).limit(3)
    result = await db_session.execute(stmt_movie)
    movies_record = result.scalars().all()
    assert movies_record, "Movies should exist in the database."

    cart = CartModel(user_id=user.id)
    db_session.add(cart)
    await db_session.commit()

    for movie in movies_record:
        cart_item = CartItemModel(cart_id=cart.id, movie_id=movie.id)
        db_session.add(cart_item)

    await db_session.commit()

    order = OrderModel(
        user_id=user.id,
        total_amount=movies_record[0].price,
        status=StatusOrderEnum.PAID
    )
    db_session.add(order)
    await db_session.commit()

    order_item = OrderItemModel(
        order_id=order.id,
        movie_id=movies_record[0].id,
        price_at_order = Decimal(movies_record[0].price)
    )
    db_session.add(order_item)
    await db_session.commit()

    access_token = jwt_manager.create_access_token({"user_id": user.id})

    email_sender_mock = AsyncMock()
    app.dependency_overrides[get_accounts_email_notificator] = lambda: email_sender_mock

    response = await client.post(
        url="/api/v1/cinema/orders/",
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert response.status_code == 200, "User should receive 200."

    expected_movies_id_dict = {
        "not_exist_movies_IDs": [],
        "paid_movies_IDs": [movies_record[0].id],
        "pending_movies_IDs": [],
    }
    email_sender_mock.notify_item_remove_from_order.assert_awaited_once_with(
        email=user.email,
        movies_id=expected_movies_id_dict,
    )


@pytest.mark.asyncio
async def test_create_order_returns_500_commit_error(
    client, db_session, jwt_manager, seed_user_groups, seed_database,
):
    """
    Validates that the endpoint returns a 500 status code and an appropriate error message.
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

    stmt_movie = select(MovieModel).limit(3)
    result = await db_session.execute(stmt_movie)
    movies_record = result.scalars().all()
    assert movies_record, "Movies should exist in the database."

    cart = CartModel(user_id=user.id)
    db_session.add(cart)
    await db_session.commit()

    for movie in movies_record:
        cart_item = CartItemModel(cart_id=cart.id, movie_id=movie.id)
        db_session.add(cart_item)

    await db_session.commit()

    access_token = jwt_manager.create_access_token({"user_id": user.id})

    with patch("routes.orders.AsyncSession.commit", side_effect=SQLAlchemyError):
        response = await client.post(
            url="/api/v1/cinema/orders/",
            headers={"Authorization": f"Bearer {access_token}"}
        )

    assert response.status_code == 500, "User should receive 500."
    assert (
        response.json()["detail"] == "An error occurred during order creating."
    ), "Unexpected error message for IntegrityError."
