import logging
from decimal import Decimal

from unittest.mock import patch, AsyncMock

import pytest
import stripe
from sqlalchemy import select

from src.config import get_accounts_email_notificator
from src.main import app
from src.models import (
    PaymentModel,
    MovieModel,
    UserModel,
    OrderModel,
    StatusOrderEnum,
    OrderItemModel,
    UserGroupModel,
    UserGroupEnum,
    StatusPaymentEnum,
    RefundModel,
    StatusRefundEnum,
    CartModel,
    CartItemModel
)


@pytest.mark.asyncio
async def test_stripe_webhook_returns_400_for_invalid_signature(client):
    with patch(
            "src.routes.payments.stripe.Webhook.construct_event"
    ) as mock_construct_event:
        mock_construct_event.side_effect = stripe.error.SignatureVerificationError(
            "Invalid signature", "Invalid signature"
        )

        response = await client.post(
            "/api/v1/cinema/payments/webhook/stripe/",
            content=b'{"test": "payload"}',
            headers={"stripe-signature": "invalid-signature"}
        )

    assert response.status_code == 400
    assert response.json() == {"error": "Invalid signature"}


@pytest.mark.asyncio
async def test_stripe_webhook_when_payment_already_processed(client, db_session):
    """
    Verify that endpoint returns message if  payment already exists and is processed.
    """
    fake_event = {
        "type": "checkout.session.completed",
        "data": {
            "object": {
                "payment_status": "paid",
                "payment_intent": "pay_in_17",
                "metadata": {
                    "order_id": "1",
                },
            }
        },
    }

    with patch("src.routes.payments.stripe.Webhook.construct_event") as mock_construct_event:
        mock_construct_event.return_value = fake_event

        payment = PaymentModel(
            user_id=1, order_id=1, external_payment_id="pay_in_17", amount=Decimal(10)
        )
        db_session.add(payment)
        await db_session.commit()

        response = await client.post(
            "/api/v1/cinema/payments/webhook/stripe/",
            content=b'{"test": "fake payload"}',
            headers={"stripe-signature": "fake-signature"},
        )

    assert response.status_code == 200
    assert response.json() == {"status": "Payment already processed"}


@pytest.mark.asyncio
async def test_stripe_webhook_when_order_not_found_when_checkout_session_completed(
        client,
        caplog
):
    """
    Verify that the endpoint returns a message and logs an error
    if the order is not found when checkout session completed.
    """
    fake_event = {
        "type": "checkout.session.completed",
        "data": {
            "object": {
                "payment_status": "paid",
                "payment_intent": "pay_in_17",
                "metadata": {
                    "order_id": "1",
                },
            }
        },
    }

    with patch(
        "src.routes.payments.stripe.Webhook.construct_event"
    ) as mock_construct_event:
        mock_construct_event.return_value = fake_event

        with caplog.at_level(logging.INFO):
            response = await client.post(
                "/api/v1/cinema/payments/webhook/stripe/",
                content=b'{"test": "fake payload"}',
                headers={"stripe-signature": "fake-signature"},
            )

    assert response.status_code == 200, "Webhook should return HTTP 200"
    assert response.json() == {"status": "Order not found"}
    assert f"Order with ID: {fake_event['data']['object']['metadata']['order_id']} not found" in caplog.messages


@pytest.mark.asyncio
async def test_stripe_webhook_refound_payment_when_order_total_amount_and_session_total_amount_missmatch(
        client, db_session, seed_database, caplog, seed_user_groups,
):
    """
    Verify that a mismatch between the order total amount and
    the session total amount is detected,
    the refund is processed, and the mismatch is logged.
    Verify that the data for the notification email is correct.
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

    user_id = user.id
    user_email = user.email

    user_cart = CartModel(user_id=user_id)
    db_session.add(user_cart)
    await db_session.commit()

    for movie in movies:
        cart_item = CartItemModel(cart_id=user_cart.id, movie_id=movie.id)
        db_session.add(cart_item)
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

    order_id = order.id

    fake_event = {
        "type": "checkout.session.completed",
        "data": {
            "object": {
                "payment_status": "paid",
                "payment_intent": "pay_int_17",
                "amount_total": int((order_total_amount + 1) * 100),
                "metadata": {
                    "order_id": order_id,
                    "user_id": user_id,
                    "email": user_email,
                },
            }
        },
    }

    fake_refund = {
        "payment_intent": "pay_int_17",
        "amount": int((order_total_amount + 1) * 100),
        "currency": "usd",
        "status": StatusRefundEnum.SUCCEEDED,
    }

    email_sender_mock = AsyncMock()
    app.dependency_overrides[get_accounts_email_notificator] = lambda: email_sender_mock

    with (
        patch(
            "src.routes.payments.stripe.Webhook.construct_event",
            return_value=fake_event,
        ),
        patch(
        "src.routes.payments.stripe.Refund.create_async",
            return_value=fake_refund,
        ),
    ):
        with caplog.at_level(logging.INFO):
            response = await client.post(
                "/api/v1/cinema/payments/webhook/stripe/",
                content=b'{"test": "fake payload"}',
                headers={"stripe-signature": "fake-signature"},
            )

    assert response.status_code == 200, "Webhook should return HTTP 200"
    assert (
               f"Stripe rejected: "
               f"user_id={fake_event["data"]["object"]["metadata"]["user_id"]}, "
               f"order_id={fake_event["data"]["object"]["metadata"]["order_id"]}, "
               f"payment_intent={fake_event["data"]["object"]["payment_intent"]}, "
               f"order_total_amount={order.total_amount:.2f}, "
               f"payment_total_amount={fake_event["data"]["object"]["amount_total"] / 100}, "
               f"reason=reason: 'Payment amount and order total amount mismatch'."
           ) in caplog.messages, "Unexpected message in logs"

    db_session.expire_all()

    stmt_payment = select(PaymentModel).where(
        PaymentModel.user_id==user_id,
        PaymentModel.external_payment_id==fake_event["data"]["object"]["payment_intent"]
    )
    result = await db_session.execute(stmt_payment)
    payment_record = result.scalar_one_or_none()
    assert payment_record is not None, "Payment record should be in the database"

    stmt_refund = select(RefundModel).where(
        RefundModel.payment_intent == fake_refund["payment_intent"]
    )
    result = await db_session.execute(stmt_refund)
    refund_payment_record = result.scalar_one_or_none()
    assert refund_payment_record is not None, "Refund payment record should be in the database"

    stmt_order = select(OrderModel).where(
        OrderModel.id == order_id,
        OrderModel.user_id == user_id)
    result = await db_session.execute(stmt_order)
    order_record = result.scalar_one_or_none()
    assert order_record is not None, "Order record should be in the database"

    stmt_cart_item = select(CartItemModel).where(
        CartItemModel.cart.has(user_id=fake_event["data"]["object"]["metadata"]["user_id"])
    )
    result = await db_session.execute(stmt_cart_item)
    cart_items_record = result.scalars().all()
    assert cart_items_record == [], \
        f"Cart items for user with id: {user_id} should not exists in the database"

    assert (
        refund_payment_record.payment_id == payment_record.id
    ), "Refund payment record payment_id does not match payment record id"
    assert (
        refund_payment_record.payment_intent == fake_refund["payment_intent"]
    ), "Refund payment record payment_intent does not match expected value"
    assert (
        refund_payment_record.refund_amount == fake_refund["amount"] / 100
    ), "Refund payment record refund_amount does not match expected value"
    assert (
        refund_payment_record.currency == fake_refund["currency"]
    ), "Refund payment record currency does not match expected value"
    assert (
        refund_payment_record.status == fake_refund["status"]
    ), "Refund payment record status does not match expected value"

    assert (
        order_record.status == StatusOrderEnum.CANCELED
    ), "Order status should be CANCELED after refund"
    assert (
        payment_record.status == StatusPaymentEnum.REFUNDED
    ), "Payment status should be REFUNDED after refund"
    assert (
        response.json()["status"] ==
        "Payment has been refunded because of an order amount mismatch with the payment amount"
    )

    email_sender_mock.notify_order_payment_mismatch_refund.assert_awaited_once_with(
        order_id=order_record.id,
        refund_amount=refund_payment_record.refund_amount,
        order_amount=order.total_amount,
        currency=refund_payment_record.currency,
        email=fake_event["data"]["object"]["metadata"]["email"],
    )


@pytest.mark.asyncio
async def test_stripe_webhook_successfully_processes_payment(
        client, db_session, seed_database, seed_user_groups
):
    """
    Verify that a successful Stripe webhook creates a payment record with
    the correct data, updates the order status to PAID, and returns a
    successful response.
    Verify that the data for the notification email is correct.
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

    user_id = user.id
    user_email = user.email

    user_cart = CartModel(user_id=user_id)
    db_session.add(user_cart)
    await db_session.commit()

    for movie in movies:
        cart_item = CartItemModel(cart_id=user_cart.id, movie_id=movie.id)
        db_session.add(cart_item)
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

    order_id = order.id

    fake_event = {
        "type": "checkout.session.completed",
        "data": {
            "object": {
                "payment_status": "paid",
                "payment_intent": "pay_int_17",
                "amount_total": int(order_total_amount * 100),
                "currency": "usd",
                "metadata": {
                    "order_id": order_id,
                    "user_id": user_id,
                    "email": user_email,
                },
            }
        },
    }

    email_sender_mock = AsyncMock()
    app.dependency_overrides[get_accounts_email_notificator] = lambda: email_sender_mock

    with patch("src.routes.payments.stripe.Webhook.construct_event", return_value=fake_event):
        response = await client.post(
            "/api/v1/cinema/payments/webhook/stripe/",
            content=b'{"test": "fake payload"}',
            headers={"stripe-signature": "fake-signature"},
        )

    assert response.status_code == 200, "Webhook should return HTTP 200"

    db_session.expire_all()

    stmt_payment = select(PaymentModel).where(
        PaymentModel.user_id==user_id,
        PaymentModel.external_payment_id==fake_event["data"]["object"]["payment_intent"]
    )
    result = await db_session.execute(stmt_payment)
    payment_record = result.scalar_one_or_none()
    assert payment_record is not None, "Payment record should be in the database"

    stmt_order = select(OrderModel).where(
        OrderModel.id == order_id,
        OrderModel.user_id == user_id)
    result = await db_session.execute(stmt_order)
    order_record = result.scalar_one_or_none()
    assert order_record is not None, "Order record should be in the database"

    stmt_cart_item = select(CartItemModel).where(
        CartItemModel.cart.has(user_id=fake_event["data"]["object"]["metadata"]["user_id"])
    )
    result = await db_session.execute(stmt_cart_item)
    cart_items_record = result.scalars().all()
    assert cart_items_record == [], \
        f"Cart items for user with id: {user_id} should not exists in the database"

    assert (
        payment_record.user_id == fake_event["data"]["object"]["metadata"]["user_id"]
    ), "Payment user_id does not match webhook user_id"
    assert (
        payment_record.order_id == fake_event["data"]["object"]["metadata"]["order_id"]
    ), "Payment order_id does not match webhook order_id"
    assert (
        payment_record.status == StatusPaymentEnum.SUCCESSFUL
    ), "Payment status should be SUCCESSFUL"
    assert (
        payment_record.amount == fake_event["data"]["object"]["amount_total"] / 100
    ), "Payment amount does not match webhook amount_total"
    assert (
        payment_record.external_payment_id
        == fake_event["data"]["object"]["payment_intent"]
    ), "Payment external_payment_id does not match webhook payment_intent"

    assert (
        order_record.status == StatusOrderEnum.PAID
    ), "Order status should be PAID after successful payment"
    assert (
        response.json()["status"] == "Payment was successful"
    ), "Webhook response status should indicate successful payment"

    email_sender_mock.notify_order_payment_success.assert_awaited_once_with(
        order_id=order_record.id,
        payment_amount=payment_record.amount,
        currency=fake_event["data"]["object"]["currency"],
        email=fake_event["data"]["object"]["metadata"]["email"],
    )


@pytest.mark.asyncio
async def test_stripe_webhook_when_order_not_found_when_checkout_session_expired(
        client,
        caplog
):
    """
    Verify that the endpoint returns a message and logs an error
    if the order is not found when checkout session expired.
    """
    fake_event = {
        "type": "checkout.session.expired",
        "data": {
            "object": {
                "payment_intent": "pay_in_17",
                "metadata": {
                    "order_id": "1",
                },
            }
        },
    }

    with patch(
        "src.routes.payments.stripe.Webhook.construct_event"
    ) as mock_construct_event:
        mock_construct_event.return_value = fake_event

        with caplog.at_level(logging.INFO):
            response = await client.post(
                "/api/v1/cinema/payments/webhook/stripe/",
                content=b'{"test": "fake payload"}',
                headers={"stripe-signature": "fake-signature"},
            )

    assert response.status_code == 200, "Webhook should return HTTP 200"
    assert response.json() == {"status": "Order not found"}
    assert f"Order with ID: {fake_event['data']['object']['metadata']['order_id']} not found" in caplog.messages


@pytest.mark.asyncio
async def test_stripe_webhook_payment_was_expired(
        client, db_session, seed_database, seed_user_groups
):
    """
    Verify that when a payment expires, the Stripe webhook creates a payment
    record with the correct data and returns a successful response.
    Verify that the data for the notification email is correct.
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

    user_id = user.id
    user_email = user.email

    user_cart = CartModel(user_id=user_id)
    db_session.add(user_cart)
    await db_session.commit()

    for movie in movies:
        cart_item = CartItemModel(cart_id=user_cart.id, movie_id=movie.id)
        db_session.add(cart_item)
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

    order_id = order.id

    fake_event = {
        "type": "checkout.session.expired",
        "data": {
            "object": {
                "payment_intent": "pay_int_17",
                "amount_total": int(order_total_amount * 100),
                "currency": "usd",
                "metadata": {
                    "order_id": order_id,
                    "user_id": user_id,
                    "email": user_email,
                },
            }
        },
    }

    email_sender_mock = AsyncMock()
    app.dependency_overrides[get_accounts_email_notificator] = lambda: email_sender_mock

    with patch("src.routes.payments.stripe.Webhook.construct_event", return_value=fake_event):
        response = await client.post(
            "/api/v1/cinema/payments/webhook/stripe/",
            content=b'{"test": "fake payload"}',
            headers={"stripe-signature": "fake-signature"},
        )

    assert response.status_code == 200, "Webhook should return HTTP 200"

    db_session.expire_all()

    stmt_payment = select(PaymentModel).where(
        PaymentModel.user_id==user_id,
        PaymentModel.external_payment_id==fake_event["data"]["object"]["payment_intent"]
    )
    result = await db_session.execute(stmt_payment)
    payment_record = result.scalar_one_or_none()
    assert payment_record is not None, "Payment record should be in the database"

    stmt_order = select(OrderModel).where(
        OrderModel.id == order_id,
        OrderModel.user_id == user_id)
    result = await db_session.execute(stmt_order)
    order_record = result.scalar_one_or_none()
    assert order_record is not None, "Order record should be in the database"

    stmt_cart_item = select(CartItemModel).where(
        CartItemModel.cart.has(user_id=fake_event["data"]["object"]["metadata"]["user_id"])
    )
    result = await db_session.execute(stmt_cart_item)
    cart_items_record = result.scalars().all()
    assert cart_items_record == [], \
        f"Cart items for user with id: {user_id} should not exists in the database"

    assert (
        payment_record.user_id == fake_event["data"]["object"]["metadata"]["user_id"]
    ), "Payment user_id does not match webhook user_id"
    assert (
        payment_record.order_id == fake_event["data"]["object"]["metadata"]["order_id"]
    ), "Payment order_id does not match webhook order_id"
    assert (
        payment_record.status == StatusPaymentEnum.CANCELED
    ), "Payment status should be CANCELED"
    assert (
        payment_record.amount == fake_event["data"]["object"]["amount_total"] / 100
    ), "Payment amount does not match webhook amount_total"
    assert (
        payment_record.external_payment_id
        == fake_event["data"]["object"]["payment_intent"]
    ), "Payment external_payment_id does not match webhook payment_intent"

    assert (
        response.json()["status"] == "Payment was expired"
    ), "Webhook response status should indicate expired payment"

    email_sender_mock.notify_order_payment_expired.assert_awaited_once_with(
        order_id=fake_event["data"]["object"]["metadata"]["order_id"],
        payment_amount=fake_event["data"]["object"]["amount_total"] / 100,
        currency=fake_event["data"]["object"]["currency"],
        email=fake_event["data"]["object"]["metadata"]["email"],
    )


@pytest.mark.asyncio
async def test_stripe_webhook_when_order_not_found_when_payment_intent_payment_failed(
        client,
        caplog
):
    """
    Verify that the endpoint returns a message and logs an error
    if the order is not found when checkout session failed.
    """
    fake_event = {
        "type": "payment_intent.payment_failed",
        "data": {
            "object": {
                "payment_intent": "pay_in_17",
                "metadata": {
                    "order_id": "1",
                },
            }
        },
    }

    with patch(
        "src.routes.payments.stripe.Webhook.construct_event"
    ) as mock_construct_event:
        mock_construct_event.return_value = fake_event

        with caplog.at_level(logging.INFO):
            response = await client.post(
                "/api/v1/cinema/payments/webhook/stripe/",
                content=b'{"test": "fake payload"}',
                headers={"stripe-signature": "fake-signature"},
            )

    assert response.status_code == 200, "Webhook should return HTTP 200"
    assert response.json() == {"status": "Order not found"}
    assert f"Order with ID: {fake_event['data']['object']['metadata']['order_id']} not found" in caplog.messages


@pytest.mark.asyncio
async def test_stripe_webhook_payment_failed(
        client, db_session, seed_database, seed_user_groups, caplog
):
    """
    Verify that when a payment fails, the Stripe webhook logs the failure
    and returns a successful response.
    Verify that the data for the notification email is correct.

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

    user_id = user.id
    user_email = user.email

    user_cart = CartModel(user_id=user_id)
    db_session.add(user_cart)
    await db_session.commit()

    for movie in movies:
        cart_item = CartItemModel(cart_id=user_cart.id, movie_id=movie.id)
        db_session.add(cart_item)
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

    order_id = order.id

    fake_event = {
        "type": "payment_intent.payment_failed",
        "data": {
            "object": {
                "payment_intent": "pay_in_17",
                "last_payment_error": {"message": "Your card was declined."},
                "currency": "usd",
                "metadata": {
                    "order_id": order_id,
                    "user_id": user_id,
                    "email": user_email,
                    "order_total_amount": int(order_total_amount * 100),
                },
            }
        },
    }

    email_sender_mock = AsyncMock()
    app.dependency_overrides[get_accounts_email_notificator] = lambda: email_sender_mock

    with patch("src.routes.payments.stripe.Webhook.construct_event", return_value=fake_event):

        with caplog.at_level(logging.INFO):
            response = await client.post(
                "/api/v1/cinema/payments/webhook/stripe/",
                content=b'{"test": "fake payload"}',
                headers={"stripe-signature": "fake-signature"},
            )

    assert response.status_code == 200, "Webhook should return HTTP 200"

    db_session.expire_all()

    stmt_payment = select(PaymentModel).where(
        PaymentModel.user_id==user_id,
        PaymentModel.external_payment_id==fake_event["data"]["object"]["payment_intent"]
    )
    result = await db_session.execute(stmt_payment)
    payment_record = result.scalar_one_or_none()
    assert payment_record is None, "Payment record should not be in the database"

    stmt_order = select(OrderModel).where(
        OrderModel.id == order_id,
        OrderModel.user_id == user_id)
    result = await db_session.execute(stmt_order)
    order_record = result.scalar_one_or_none()
    assert order_record is not None, "Order record should be in the database"

    stmt_cart_item = select(CartItemModel).where(
        CartItemModel.cart.has(user_id=fake_event["data"]["object"]["metadata"]["user_id"])
    )
    result = await db_session.execute(stmt_cart_item)
    cart_items_record = result.scalars().all()
    assert cart_items_record == [], \
        f"Cart items for user with id: {user_id} should not exists in the database"

    assert (
               f"Payment failed for order with ID: "
               f"{fake_event["data"]["object"]['metadata']['order_id']} "
               f"because of {fake_event["data"]["object"]["last_payment_error"]["message"]}"
           ) in caplog.messages, "Unexpected message in logs"

    assert (
        response.json()["status"] == "Payment failed"
    ), "Webhook response status should indicate failed payment"

    email_sender_mock.notify_order_payment_failed.assert_awaited_once_with(
        order_id=fake_event["data"]["object"]["metadata"]["order_id"],
        order_total_amount=fake_event["data"]["object"]["metadata"]["order_total_amount"],
        currency=fake_event["data"]["object"]["currency"],
        error_message=fake_event["data"]["object"]["last_payment_error"]["message"]  ,
        email=fake_event["data"]["object"]["metadata"]["email"],
    )
