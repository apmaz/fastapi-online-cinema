from datetime import timedelta
from decimal import Decimal

import pytest
from sqlalchemy import select, func

from src.models import (
    UserGroupModel,
    UserGroupEnum,
    MovieModel,
    UserModel,
    OrderModel,
    StatusOrderEnum,
    OrderItemModel
)


@pytest.mark.asyncio
async def test_get_orders_list_returns_401_when_not_authenticated(client):
    """
    Verify that access is denied when the user is not authenticated.
    """

    response = await client.get("/api/v1/cinema/orders/")

    assert (
        response.status_code == 401
    ), "Expected status code 401 for an unauthenticated user."

    assert (
        response.json()["detail"] == "Not authenticated"
    ), "Unexpected error message for an unauthenticated user."


@pytest.mark.asyncio
async def test_get_orders_list_returns_401_for_invalid_access_token(client):
    """
    Verify that users with an invalid access token cannot access the endpoint.
    """
    response = await client.get(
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
async def test_get_orders_list_returns_401_when_authenticated_user_does_not_exist(
    client, jwt_manager
):
    """
    Verify that access is denied when the user does not exist.
    """
    access_token = jwt_manager.create_access_token({"user_id": 17})

    response = await client.get(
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
async def test_get_orders_list_returns_401_for_expired_access_token(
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
async def test_get_orders_list_returns_200_success_user_can_get_only_own_orders(
    client, db_session, jwt_manager, seed_user_groups, seed_database
):
    """
    Verify that the endpoint returns HTTP 200 and the authenticated user's orders.
    Check that it returns correct count orders in response.
    Check that current user can see only your own orders.
    Check that each order in the response matches the fields defined in `OrderListSchema`.

    """
    stmt = select(UserGroupModel).where(UserGroupModel.name == UserGroupEnum.USER)
    result = await db_session.execute(stmt)
    user_group = result.scalar_one_or_none()
    assert user_group is not None, "Default user group should exist."

    current_user = UserModel.create(
        email="testcurrenuser@example.com",
        raw_password="StrongPassword123!",
        group_id=user_group.id,
    )
    current_user.is_active = True

    db_session.add(current_user)
    await db_session.commit()

    user = UserModel.create(
        email="testuser@example.com",
        raw_password="StrongPassword123!",
        group_id=user_group.id,
    )
    user.is_active = True

    db_session.add(user)
    await db_session.commit()

    stmt = select(MovieModel).limit(3)
    result = await db_session.execute(stmt)
    movies_order_1 = result.scalars().all()
    assert movies_order_1, "Movie should exist in the database."

    stmt = select(MovieModel).offset(3).limit(3)
    result = await db_session.execute(stmt)
    movies_order_2 = result.scalars().all()
    assert movies_order_2, "Movie should exist in the database."

    stmt = select(MovieModel).offset(6).limit(3)
    result = await db_session.execute(stmt)
    movies_order_3 = result.scalars().all()
    assert movies_order_3, "Movie should exist in the database."

    order_1_total_amount = Decimal(sum([movie.price for movie in movies_order_1]))
    order_2_total_amount = Decimal(sum([movie.price for movie in movies_order_2]))
    order_3_total_amount = Decimal(sum([movie.price for movie in movies_order_3]))

    order_1 = OrderModel(user_id=current_user.id, status=StatusOrderEnum.PENDING, total_amount=order_1_total_amount)
    order_2 = OrderModel(user_id=current_user.id, status=StatusOrderEnum.PENDING, total_amount=order_2_total_amount)
    order_3 = OrderModel(user_id=user.id, status=StatusOrderEnum.PENDING, total_amount=order_3_total_amount)
    db_session.add_all((order_1, order_2, order_3))
    await db_session.commit()

    for movie in movies_order_1:
        order_item = OrderItemModel(
            movie_id=movie.id,
            order_id=order_1.id,
            price_at_order=movie.price
        )
        db_session.add(order_item)
    await db_session.commit()

    for movie in movies_order_2:
        order_item = OrderItemModel(
            movie_id=movie.id,
            order_id=order_2.id,
            price_at_order=movie.price
        )
        db_session.add(order_item)
    await db_session.commit()

    for movie in movies_order_3:
        order_item = OrderItemModel(
            movie_id=movie.id,
            order_id=order_3.id,
            price_at_order=movie.price
        )
        db_session.add(order_item)
    await db_session.commit()

    access_token = jwt_manager.create_access_token({"user_id": current_user.id})
    response = await client.get(
        f"/api/v1/cinema/orders/",
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert response.status_code == 200, "User should receive 200."
    response_data = response.json()

    stmt = select(func.count(OrderModel.id))
    result = await db_session.execute(stmt)
    count_all_orders_in_db = result.scalar_one_or_none()

    stmt = select(func.count(OrderModel.id)).where(
        OrderModel.user_id == current_user.id
    )
    result = await db_session.execute(stmt)
    count_current_user_orders = result.scalar_one_or_none()

    assert (
            count_all_orders_in_db > count_current_user_orders
    ), "Count all orders in the database must be greater then count orders current user"
    assert (
            len(response_data["orders"]) == count_current_user_orders
    ), f"Expected {count_current_user_orders} order(s) in the response, but got a different count"

    for order in response_data["orders"]:
        assert order["user_id"] == current_user.id, "Id should be the same"

    expected_fields = {
        "id",
        "user_id",
        "created_at",
        "status",
        "order_items"
    }

    for order in response_data["orders"]:
        assert (
                set(order.keys()) == expected_fields
        ), f"Order fields do not match schema. Expected: {expected_fields}, but got: {set(order.keys())}"
