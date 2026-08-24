import logging
from datetime import timedelta
from decimal import Decimal
from unittest.mock import patch, AsyncMock, MagicMock

import pytest
import stripe
from sqlalchemy import select

from config import get_settings
from src.models import (
    UserGroupModel,
    UserGroupEnum,
    MovieModel,
    UserModel,
    OrderModel,
    StatusOrderEnum,
    OrderItemModel
)

settings = get_settings()

@pytest.mark.asyncio
async def test_create_checkout_session_returns_401_when_not_authenticated(client):
    """
    Verify that access is denied when the user is not authenticated.
    """

    response = await client.post("/api/v1/cinema/payments/1/checkout_session/")

    assert (
        response.status_code == 401
    ), "Expected status code 401 for an unauthenticated user."

    assert (
        response.json()["detail"] == "Not authenticated"
    ), "Unexpected error message for an unauthenticated user."


@pytest.mark.asyncio
async def test_create_checkout_session_returns_401_for_invalid_access_token(client):
    """
    Verify that users with an invalid access token cannot access the endpoint.
    """
    response = await client.post(
        "/api/v1/cinema/payments/1/checkout_session/",
        headers={"Authorization": f"Bearer invalid_access_token"},
    )

    assert (
        response.status_code == 401
    ), "Expected status code 401 for an invalid access token."

    assert (
        response.json()["detail"] == "Invalid token."
    ), "Unexpected error message for an invalid token."


@pytest.mark.asyncio
async def test_create_checkout_session_returns_401_when_authenticated_user_does_not_exist(
    client, jwt_manager
):
    """
    Verify that access is denied when the user does not exist.
    """
    access_token = jwt_manager.create_access_token({"user_id": 17})

    response = await client.post(
        "/api/v1/cinema/payments/1/checkout_session/",
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert (
        response.status_code == 401
    ), "Expected status code 401 when the user does not exist."

    assert (
        response.json()["detail"] == "User does not exist."
    ), "Unexpected error message for a nonexistent user."


@pytest.mark.asyncio
async def test_create_checkout_session_returns_401_for_expired_access_token(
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
        "/api/v1/cinema/payments/1/checkout_session/",
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert (
        response.status_code == 401
    ), "Expected status code 401 for token has expired."

    assert (
        response.json()["detail"] == "Token has expired."
    ), "Unexpected error message for token has expired."


@pytest.mark.asyncio
async def test_create_checkout_session_returns_404_order_not_found(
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

    response = await client.post(
        url=f"/api/v1/cinema/payments/{not_existing_order_id}/checkout_session/",
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert response.status_code == 404, "User should receive 404"
    assert response.json()["detail"] == "Order not found."


@pytest.mark.asyncio
async def test_create_checkout_session_updates_order_total_amount_when_sum_mismatch(
    client,
    db_session,
    jwt_manager,
    seed_user_groups,
    seed_database,
    caplog
):
    """"
    Verify that the order total amount is corrected when it differs
    from the sum of its order items and the change is logged.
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

    amount_error = Decimal(10)

    true_order_total_amount = Decimal(sum([movie.price for movie in movies]))
    order = OrderModel(
        user_id=user.id,
        status=StatusOrderEnum.PENDING,
        total_amount=true_order_total_amount + amount_error,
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
    old_order_total_amount = order.total_amount

    with caplog.at_level(logging.INFO):
        response = await client.post(
            url=f"/api/v1/cinema/payments/{order_id}/checkout_session/",
            headers={"Authorization": f"Bearer {access_token}"},
        )

    assert response.status_code == 200, "User should receive 200"
    expected_log = f"Sum of order with id: {order_id} changed from {old_order_total_amount:.2f} to {true_order_total_amount:.2f}"

    assert expected_log in caplog.messages, "Unexpected message in logs"

    db_session.expire_all()

    stmt = select(OrderModel).where(OrderModel.id == order_id)
    result = await db_session.execute(stmt)
    order_record = result.scalar_one_or_none()

    actual_order_total_amount = order_record.total_amount

    assert (
            actual_order_total_amount == true_order_total_amount
    ), "Value order's total amount should match"


@pytest.mark.asyncio
async def test_create_checkout_session_check_correct_transmitted_data_to_stipe(
    client,
    db_session,
    jwt_manager,
    seed_user_groups,
    seed_database,
    monkeypatch,
):
    """
    Verify that the correct line items, metadata, payment intent data,
    payment mode, URLs, and customer email are transmitted to Stripe.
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

    mock_session = MagicMock()
    mock_session.url = "https://stripe.test/checkout"

    mock_create_async = AsyncMock(return_value=mock_session)

    monkeypatch.setattr(stripe.checkout.Session, "create_async", mock_create_async)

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
    response = await client.post(
        url=f"/api/v1/cinema/payments/{order_id}/checkout_session/",
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert response.status_code == 200, "User should receive 200"
    response_data = response.json()

    kwargs = mock_create_async.call_args.kwargs

    assert kwargs["line_items"] == [
                {
                    "price_data": {
                        "currency": "usd",
                        "product_data": {"name": movie.name},
                        "unit_amount": int(movie.price * 100),
                    },
                    "quantity": 1,
                }
                for movie in movies
    ]

    assert kwargs["metadata"] == {
                "user_id": user.id,
                "email": user.email,
                "order_id": order_id,
                "order_total_amount": order.total_amount,
            }

    assert kwargs["payment_intent_data"] == {
            "metadata": {
                "user_id": user.id,
                "email": user.email,
                "order_id": order_id,
                "order_total_amount": order.total_amount,
            }
    }

    assert kwargs["mode"] == "payment"
    assert (kwargs["success_url"] == settings.BASE_URL
            + settings.API_VERSION_PREFIX
            + "/payments/success?session_id={CHECKOUT_SESSION_ID}")
    assert (kwargs["cancel_url"] == settings.BASE_URL
            + settings.API_VERSION_PREFIX + "/payments/cancel")
    assert kwargs["customer_email"] == user.email
    assert response_data["checkout_url"] == "https://stripe.test/checkout"

