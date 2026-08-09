from datetime import timedelta
from decimal import Decimal
from unittest.mock import patch

import pytest
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError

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
async def test_cancel_order_by_id_returns_401_when_not_authenticated(client):
    """
    Verify that access is denied when the user is not authenticated.
    """

    response = await client.patch("/api/v1/cinema/orders/1/cancel/")

    assert (
        response.status_code == 401
    ), "Expected status code 401 for an unauthenticated user."

    assert (
        response.json()["detail"] == "Not authenticated"
    ), "Unexpected error message for an unauthenticated user."


@pytest.mark.asyncio
async def test_cancel_order_by_id_returns_401_for_invalid_access_token(client):
    """
    Verify that users with an invalid access token cannot access the endpoint.
    """
    response = await client.patch(
        "/api/v1/cinema/orders/1/cancel/",
        headers={"Authorization": f"Bearer invalid_access_token"},
    )

    assert (
        response.status_code == 401
    ), "Expected status code 401 for an invalid access token."

    assert (
        response.json()["detail"] == "Invalid token."
    ), "Unexpected error message for an invalid token."


@pytest.mark.asyncio
async def test_cancel_order_by_id_returns_401_when_authenticated_user_does_not_exist(
    client, jwt_manager
):
    """
    Verify that access is denied when the user does not exist.
    """
    access_token = jwt_manager.create_access_token({"user_id": 17})

    response = await client.patch(
        "/api/v1/cinema/orders/1/cancel/",
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert (
        response.status_code == 401
    ), "Expected status code 401 when the user does not exist."

    assert (
        response.json()["detail"] == "User does not exist."
    ), "Unexpected error message for a nonexistent user."


@pytest.mark.asyncio
async def test_cancel_order_by_id_returns_401_for_expired_access_token(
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
        "/api/v1/cinema/orders/1/cancel/",
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert (
        response.status_code == 401
    ), "Expected status code 401 for token has expired."

    assert (
        response.json()["detail"] == "Token has expired."
    ), "Unexpected error message for token has expired."


@pytest.mark.asyncio
async def test_cancel_order_by_id_returns_404_order_not_found(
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
    url = f"/api/v1/cinema/orders/{not_existing_order_id}/cancel/"
    response = await client.patch(
        url=url,
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert response.status_code == 404, "User should receive 404"
    assert response.json()["detail"] == "Order not found."


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "order_status, error_massage_detail",
    [
        (
        StatusOrderEnum.CANCELED.value,
        "Order cannot be canceled because it is already canceled."),
        (
        StatusOrderEnum.PAID.value,
        "Order cannot be canceled because it is already paid."),
        (
        StatusOrderEnum.REFUNDED.value,
        "Order cannot be canceled because it was refunded."),
    ],
)
async def test_cancel_order_by_id_returns_400_when_status_paid_canceled_or_refunded(
    client,
    db_session,
    jwt_manager,
    seed_user_groups,
    seed_database,
    order_status,
    error_massage_detail
):
    """
    Verify if an order with the received ID has payment status PAID, CANCELED or REFUNDED
    an HTTP 400 error is returned.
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

    stmt = select(MovieModel).limit(1)
    result = await db_session.execute(stmt)
    movie = result.scalars().first()
    assert movie, "Movie should exist in the database."

    order = OrderModel(
        user_id=user.id,
        status=order_status,
        total_amount=Decimal(17),
    )

    db_session.add(order)
    await db_session.commit()

    order_item = OrderItemModel(
            movie_id=movie.id, order_id=order.id, price_at_order=movie.price
        )

    db_session.add(order_item)
    await db_session.commit()

    order_id = order.id
    access_token = jwt_manager.create_access_token({"user_id": user.id})
    url = f"/api/v1/cinema/orders/{order_id}/cancel/"
    response = await client.patch(
        url=url,
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert response.status_code == 400, "User should receive 400"
    assert response.json()["detail"] == error_massage_detail


@pytest.mark.asyncio
async def test_cancel_order_by_id_returns_200_canceled_order_success(
    client,
    db_session,
    jwt_manager,
    seed_user_groups,
    seed_database,
):
    """
    Verify that the order was canceled successfully.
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

    stmt = select(MovieModel).limit(1)
    result = await db_session.execute(stmt)
    movie = result.scalars().first()
    assert movie, "Movie should exist in the database."

    order = OrderModel(
        user_id=user.id,
        status=StatusOrderEnum.PENDING,
        total_amount=Decimal(17),
    )

    db_session.add(order)
    await db_session.commit()

    order_item = OrderItemModel(
            movie_id=movie.id, order_id=order.id, price_at_order=movie.price
        )

    db_session.add(order_item)
    await db_session.commit()

    order_id = order.id
    access_token = jwt_manager.create_access_token({"user_id": user.id})
    url = f"/api/v1/cinema/orders/{order_id}/cancel/"
    response = await client.patch(
        url=url,
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert response.status_code == 200, "User should receive 200"

    db_session.expire_all()

    stmt = select(OrderModel).where(OrderModel.id == order_id)
    result = await db_session.execute(stmt)
    order_record = result.scalar_one_or_none()
    assert order_record is not None, "Order record should exist in the database."

    assert order_record.status == StatusOrderEnum.CANCELED, "Order payment status should be canceled."


@pytest.mark.asyncio
async def test_cancel_order_by_id_returns_500_commit_error(
    client,
    db_session,
    jwt_manager,
    seed_user_groups,
    seed_database,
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

    stmt = select(MovieModel).limit(1)
    result = await db_session.execute(stmt)
    movie = result.scalars().first()
    assert movie, "Movie should exist in the database."

    order = OrderModel(
        user_id=user.id,
        status=StatusOrderEnum.PENDING,
        total_amount=Decimal(17),
    )

    db_session.add(order)
    await db_session.commit()

    order_item = OrderItemModel(
        movie_id=movie.id, order_id=order.id, price_at_order=movie.price
    )

    db_session.add(order_item)
    await db_session.commit()

    order_id = order.id
    access_token = jwt_manager.create_access_token({"user_id": user.id})
    with patch("routes.orders.AsyncSession.commit", side_effect=SQLAlchemyError):
        response = await client.patch(
            url=f"/api/v1/cinema/orders/{order_id}/cancel/",
            headers={"Authorization": f"Bearer {access_token}"},
        )

    assert response.status_code == 500, "User should receive 500."
    assert (
        response.json()["detail"] == "An error occurred during cancel order."
    ), "Unexpected error message for IntegrityError."

    db_session.expire_all()

    stmt = select(OrderModel).where(OrderModel.id == order_id)
    result = await db_session.execute(stmt)
    order_record = result.scalar_one_or_none()
    assert order_record is not None, "Order record should exist in the database."

    assert (
        order_record.status == StatusOrderEnum.PENDING
    ), "Order payment status should be banding."
