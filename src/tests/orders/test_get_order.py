import datetime
from datetime import timedelta
from decimal import Decimal

import pytest
from sqlalchemy import select
from sqlalchemy.orm import selectinload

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
async def test_get_order_by_id_returns_401_when_not_authenticated(client):
    """
    Verify that access is denied when the user is not authenticated.
    """

    response = await client.get("/api/v1/cinema/orders/1/")

    assert (
        response.status_code == 401
    ), "Expected status code 401 for an unauthenticated user."

    assert (
        response.json()["detail"] == "Not authenticated"
    ), "Unexpected error message for an unauthenticated user."


@pytest.mark.asyncio
async def test_get_order_by_id_returns_401_for_invalid_access_token(client):
    """
    Verify that users with an invalid access token cannot access the endpoint.
    """
    response = await client.get(
        "/api/v1/cinema/orders/1/",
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
async def test_get_order_by_id_returns_401_when_authenticated_user_does_not_exist(
    client, jwt_manager
):
    """
    Verify that access is denied when the user does not exist.
    """
    access_token = jwt_manager.create_access_token({"user_id": 17})

    response = await client.get(
        "/api/v1/cinema/orders/1/",
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert (
        response.status_code == 401
    ), "Expected status code 401 when the user does not exist."

    assert (
        response.json()["detail"] == "User does not exist."
    ), "Unexpected error message for a nonexistent user."


@pytest.mark.asyncio
async def test_get_order_by_id_returns_401_for_expired_access_token(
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
        "/api/v1/cinema/orders/1/",
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert (
        response.status_code == 401
    ), "Expected status code 401 for token has expired."

    assert (
        response.json()["detail"] == "Token has expired."
    ), "Unexpected error message for token has expired."


@pytest.mark.asyncio
async def test_get_order_by_id_returns_200_for_authenticated_user(
    client, db_session, jwt_manager, seed_user_groups, seed_database
):
    """
    Verify that an authenticated user can access the endpoint and retrieve an order by ID.
    """
    stmt = select(UserGroupModel).where(UserGroupModel.name == UserGroupEnum.USER)
    result = await db_session.execute(stmt)
    user_group = result.scalar_one_or_none()
    assert user_group is not None, "Default user group should exist."

    stmt = select(MovieModel).limit(5)
    result = await db_session.execute(stmt)
    movies = result.scalars().all()
    assert movies is not None, "Movie should exist in the database."

    user = UserModel.create(
        email="testuser@example.com",
        raw_password="StrongPassword123!",
        group_id=user_group.id,
    )
    user.is_active = True

    db_session.add(user)
    await db_session.commit()

    order_total_amount = Decimal(sum([movie.price for movie in movies]))
    order = OrderModel(
        user_id=user.id,
        status=StatusOrderEnum.PENDING,
        total_amount=order_total_amount,
    )
    db_session.add(order)
    await db_session.commit()

    for movie in movies:
        order_item = OrderItemModel(
            movie_id=movie.id, order_id=order.id, price_at_order=movie.price
        )
        db_session.add(order_item)
    await db_session.commit()

    access_token = jwt_manager.create_access_token({"user_id": user.id})
    order_id = order.id
    response = await client.get(
        f"/api/v1/cinema/orders/{order_id}/",
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert response.status_code == 200, "Authenticated user should receive 200"
    response_data = response.json()

    assert response_data["id"] == order.id
    assert response_data["user_id"] == user.id
    assert datetime.datetime.fromisoformat(response_data["created_at"].replace("Z", "+00:00")) == order.created_at
    assert response_data["status"] == order.status

    stmt = select(OrderModel).where(OrderModel.id == order_id).options(selectinload(OrderModel.order_items))
    result = await db_session.execute(stmt)
    order_record = result.scalars().first()

    assert len(response_data["order_items"]) == len(order_record.order_items)

    db_order_items = {item.movie_id: item for item in order_record.order_items}

    for item in response_data["order_items"]:
        db_item = db_order_items[item["movie_id"]]

        assert item["id"] == db_item.id, "Id should match"
        assert item["order_id"] == db_item.order_id, "Order_id should match"
        assert item["movie_id"] == db_item.movie_id, "Movie id should match"
        assert (
            Decimal(item["price_at_order"]) == db_item.price_at_order
        ), "Price at order should be the same."


@pytest.mark.asyncio
async def test_get_order_by_id_returns_404_order_not_found(
    client, db_session, jwt_manager, seed_user_groups, seed_database
):
    """
    Verify if an order with the received ID not found, an HTTP 404 error is returned.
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

    not_existing_order_id = 17
    access_token = jwt_manager.create_access_token({"user_id": user.id})
    url = f"/api/v1/cinema/orders/{not_existing_order_id}/"
    response = await client.get(
        url=url,
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert response.status_code == 404, "User should receive 404"
    assert response.json()["detail"] == "Order not found."
