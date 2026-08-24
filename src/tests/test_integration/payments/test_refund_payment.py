from datetime import timedelta
from decimal import Decimal
from unittest.mock import patch, AsyncMock

import pytest
from sqlalchemy import select
from sqlalchemy.orm import selectinload
from stripe import StripeError

from src.config import get_accounts_email_notificator
from src.main import app
from src.models import (
    PaymentModel,
    StatusPaymentEnum,
    StatusRefundEnum,
    OrderModel,
    StatusOrderEnum,
    RefundModel,
    UserGroupModel,
    UserGroupEnum,
    UserModel
)


@pytest.mark.asyncio
async def test_refund_payment_returns_401_when_not_authenticated(client):
    """
    Verify that access is denied when the user is not authenticated.
    """

    response = await client.post("/api/v1/cinema/payments/1/refund/")

    assert (
        response.status_code == 401
    ), "Expected status code 401 for an unauthenticated user."

    assert (
        response.json()["detail"] == "Not authenticated"
    ), "Unexpected error message for an unauthenticated user."


@pytest.mark.asyncio
async def test_refund_payment_returns_401_for_invalid_access_token(client):
    """
    Verify that users with an invalid access token cannot access the endpoint.
    """
    response = await client.post(
        "/api/v1/cinema/payments/1/refund/",
        headers={"Authorization": f"Bearer invalid_access_token"},
    )

    assert (
        response.status_code == 401
    ), "Expected status code 401 for an invalid access token."

    assert (
        response.json()["detail"] == "Invalid token."
    ), "Unexpected error message for an invalid token."


@pytest.mark.asyncio
async def test_refund_payment_returns_401_when_authenticated_user_does_not_exist(
    client, jwt_manager
):
    """
    Verify that access is denied when the user does not exist.
    """
    access_token = jwt_manager.create_access_token({"user_id": 17})

    response = await client.post(
        "/api/v1/cinema/payments/1/refund/",
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert (
        response.status_code == 401
    ), "Expected status code 401 when the user does not exist."

    assert (
        response.json()["detail"] == "User does not exist."
    ), "Unexpected error message for a nonexistent user."


@pytest.mark.asyncio
async def test_refund_payment_returns_401_for_expired_access_token(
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
        "/api/v1/cinema/payments/1/refund/",
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert (
        response.status_code == 401
    ), "Expected status code 401 for token has expired."

    assert (
        response.json()["detail"] == "Token has expired."
    ), "Unexpected error message for token has expired."


@pytest.mark.asyncio
async def test_refund_payment_returns_403_for_authenticated_user(
    client, db_session, jwt_manager, seed_user_groups
):
    """
    Verify that authenticated user cannot access the endpoint.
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
    response = await client.post(
        "/api/v1/cinema/payments/1/refund/",
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert (
        response.status_code == 403
    ), "Authenticated user should receive 403 Forbidden."


@pytest.mark.asyncio
async def test_refund_payment_returns_403_for_moderator_user(
    client, db_session, jwt_manager, seed_user_groups
):
    """
    Verify that moderator user cannot access the endpoint.
    """
    stmt = select(UserGroupModel).where(UserGroupModel.name == UserGroupEnum.MODERATOR)
    result = await db_session.execute(stmt)
    moderator_group = result.scalar_one_or_none()
    assert moderator_group is not None, "Default moderator group should exist."

    moderator = UserModel.create(
        email="testmoderator@example.com",
        raw_password="StrongPassword123!",
        group_id=moderator_group.id,
    )
    moderator.is_active = True
    db_session.add(moderator)
    await db_session.commit()

    access_token = jwt_manager.create_access_token({"user_id": moderator.id})
    response = await client.post(
        "/api/v1/cinema/payments/1/refund/",
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert (
        response.status_code == 403
    ), "Authenticated user should receive 403 Forbidden."


@pytest.mark.asyncio
async def test_refund_payment_returns_404_when_payment_not_found(
    client, db_session, jwt_manager, seed_user_groups
):
    """
    Verify that the user receives a 404 error if a payment with the given id not found.
    """
    stmt = select(UserGroupModel).where(UserGroupModel.name == UserGroupEnum.ADMIN)
    result = await db_session.execute(stmt)
    admin_group = result.scalar_one_or_none()
    assert admin_group is not None, "Default admin group should exist."

    admin = UserModel.create(
        email="testadmin@example.com",
        raw_password="StrongPassword123!",
        group_id=admin_group.id,
    )
    admin.is_active = True
    db_session.add(admin)
    await db_session.commit()

    access_token = jwt_manager.create_access_token({"user_id": admin.id})
    not_existing_payment_id = 17
    response = await client.post(
        f"/api/v1/cinema/payments/{not_existing_payment_id}/refund/",
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert response.status_code == 404, "User should receive 404."
    assert "Payment not found" in response.json()["detail"], f"Unexpected error message: {response.json()['detail']}"


@pytest.mark.parametrize(
    "payment_status, expected_detail",
    [
        (StatusPaymentEnum.CANCELED, "You cannot refund a canceled payment"),
        (StatusPaymentEnum.REFUNDED,  "Payment is already refunded"),
    ],
)
@pytest.mark.asyncio
async def test_refund_payment_returns_400_when_payment_status_is_canceled_or_refunded(
    client,
    db_session,
    jwt_manager,
    seed_user_groups,
    payment_status,
    expected_detail
):
    """
    Verify that the user receives a 400 error if the payment status is canceled or refunded.
    """
    stmt = select(UserGroupModel).where(UserGroupModel.name == UserGroupEnum.ADMIN)
    result = await db_session.execute(stmt)
    admin_group = result.scalar_one_or_none()
    assert admin_group is not None, "Default admin group should exist."

    stmt = select(UserGroupModel).where(UserGroupModel.name == UserGroupEnum.USER)
    result = await db_session.execute(stmt)
    user_group = result.scalar_one_or_none()
    assert user_group is not None, "Default user group should exist."

    admin = UserModel.create(
        email="testadmin@example.com",
        raw_password="StrongPassword123!",
        group_id=admin_group.id,
    )
    admin.is_active = True

    user = UserModel.create(
        email="testuser@example.com",
        raw_password="StrongPassword123!",
        group_id=user_group.id,
    )
    user.is_active = True
    db_session.add_all((admin, user))
    await db_session.commit()

    amount = Decimal(17)
    order = OrderModel(
        user_id=user.id,
        status=StatusOrderEnum.PENDING,
        total_amount=amount,
    )
    db_session.add(order)
    await db_session.commit()

    payment = PaymentModel(
        user_id=user.id,
        order_id=order.id,
        status=payment_status,
        amount = amount,
        external_payment_id = "pay_id_17"
    )
    db_session.add(payment)
    await db_session.commit()

    access_token = jwt_manager.create_access_token({"user_id": admin.id})
    payment_id = payment.id
    response = await client.post(
        f"/api/v1/cinema/payments/{payment_id}/refund/",
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert response.status_code == 400, "User should receive 400."
    assert (
        expected_detail in response.json()["detail"]
    ), f"Unexpected error message: {response.json()['detail']}"


@pytest.mark.asyncio
async def test_refund_payment_returns_404_when_payment_order_not_found(
    client, db_session, jwt_manager, seed_user_groups,
):
    """
    Verify that the user receives a 404 error if the payment's order is not found.
    """
    stmt = select(UserGroupModel).where(UserGroupModel.name == UserGroupEnum.ADMIN)
    result = await db_session.execute(stmt)
    admin_group = result.scalar_one_or_none()
    assert admin_group is not None, "Default admin group should exist."

    stmt = select(UserGroupModel).where(UserGroupModel.name == UserGroupEnum.USER)
    result = await db_session.execute(stmt)
    user_group = result.scalar_one_or_none()
    assert user_group is not None, "Default user group should exist."

    admin = UserModel.create(
        email="testadmin@example.com",
        raw_password="StrongPassword123!",
        group_id=admin_group.id,
    )
    admin.is_active = True

    user = UserModel.create(
        email="testuser@example.com",
        raw_password="StrongPassword123!",
        group_id=user_group.id,
    )
    user.is_active = True
    db_session.add_all((admin, user))
    await db_session.commit()

    amount = Decimal(17)
    not_existing_order_id = 10
    payment = PaymentModel(
        user_id=user.id,
        order_id=not_existing_order_id,
        status=StatusPaymentEnum.SUCCESSFUL,
        amount=amount,
        external_payment_id="pay_id_17",
    )
    db_session.add(payment)
    await db_session.commit()

    access_token = jwt_manager.create_access_token({"user_id": admin.id})
    payment_id = payment.id
    response = await client.post(
        f"/api/v1/cinema/payments/{payment_id}/refund/",
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert (
        response.status_code == 404, "User should receive 404."
    ), "Authenticated user should receive 404 Not Found."
    assert (
            response.json()["detail"] == "Order not found"
    ), f"Unexpected error message: {response.json()['detail']}"


@pytest.mark.asyncio
async def test_refund_payment_returns_400_when_stripe_error(
    client, db_session, jwt_manager, seed_user_groups,
):
    """
    Verify that a 400 error is returned when a Stripe error occurs.
    """
    stmt = select(UserGroupModel).where(UserGroupModel.name == UserGroupEnum.ADMIN)
    result = await db_session.execute(stmt)
    admin_group = result.scalar_one_or_none()
    assert admin_group is not None, "Default admin group should exist."

    stmt = select(UserGroupModel).where(UserGroupModel.name == UserGroupEnum.USER)
    result = await db_session.execute(stmt)
    user_group = result.scalar_one_or_none()
    assert user_group is not None, "Default user group should exist."

    admin = UserModel.create(
        email="testadmin@example.com",
        raw_password="StrongPassword123!",
        group_id=admin_group.id,
    )
    admin.is_active = True

    user = UserModel.create(
        email="testuser@example.com",
        raw_password="StrongPassword123!",
        group_id=user_group.id,
    )
    user.is_active = True
    db_session.add_all((admin, user))
    await db_session.commit()

    amount = Decimal(17)
    order = OrderModel(
        user_id=user.id,
        status=StatusOrderEnum.PENDING,
        total_amount=amount,
    )
    db_session.add(order)
    await db_session.commit()

    payment = PaymentModel(
        user_id=user.id,
        order_id=order.id,
        status=StatusPaymentEnum.SUCCESSFUL,
        amount=amount,
        external_payment_id="pay_id_17"
    )
    db_session.add(payment)
    await db_session.commit()

    with patch(
            "src.routes.payments.stripe.Refund.create_async",
            side_effect=StripeError("Stripe refund failed")
    ) as mock_refund:
        access_token = jwt_manager.create_access_token({"user_id": admin.id})
        response = await client.post(
            f"/api/v1/cinema/payments/{payment.id}/refund/",
            headers={"Authorization": f"Bearer {access_token}"},
        )

        mock_refund.assert_awaited_once_with(payment_intent="pay_id_17")

    assert response.status_code == 400, "User should receive 400."
    assert (
        "Stripe refund failed" in response.json()["detail"]
    ), f"Unexpected error message: {response.json()['detail']}"


@pytest.mark.parametrize(
    "refund_status, expected_detail",
    [
        (StatusRefundEnum.PENDING, "Refund failed"),
        (StatusRefundEnum.FAILED, "Refund failed"),
    ],
)
@pytest.mark.asyncio
async def test_refund_payment_returns_400_when_refund_status_not_equal_succeeded(
    client,
    db_session,
    jwt_manager,
    seed_user_groups,
    refund_status,
    expected_detail
):
    """
    Verify that a 400 error is returned if the refund status is not "succeeded".
    """
    stmt = select(UserGroupModel).where(UserGroupModel.name == UserGroupEnum.ADMIN)
    result = await db_session.execute(stmt)
    admin_group = result.scalar_one_or_none()
    assert admin_group is not None, "Default admin group should exist."

    stmt = select(UserGroupModel).where(UserGroupModel.name == UserGroupEnum.USER)
    result = await db_session.execute(stmt)
    user_group = result.scalar_one_or_none()
    assert user_group is not None, "Default user group should exist."

    admin = UserModel.create(
        email="testadmin@example.com",
        raw_password="StrongPassword123!",
        group_id=admin_group.id,
    )
    admin.is_active = True

    user = UserModel.create(
        email="testuser@example.com",
        raw_password="StrongPassword123!",
        group_id=user_group.id,
    )
    user.is_active = True
    db_session.add_all((admin, user))
    await db_session.commit()

    amount = Decimal(17)
    order = OrderModel(
        user_id=user.id,
        status=StatusOrderEnum.PENDING,
        total_amount=amount,
    )
    db_session.add(order)
    await db_session.commit()

    payment = PaymentModel(
        user_id=user.id,
        order_id=order.id,
        status=StatusPaymentEnum.SUCCESSFUL,
        amount=amount,
        external_payment_id="pay_id_17"
    )
    db_session.add(payment)
    await db_session.commit()

    fake_refund = {
        "payment_intent": "pay_int_17",
        "amount": int(10 * 100),
        "currency": "usd",
        "status": refund_status
    }
    with patch("src.routes.payments.stripe.Refund.create_async", return_value=fake_refund):
        access_token = jwt_manager.create_access_token({"user_id": admin.id})
        response = await client.post(
            f"/api/v1/cinema/payments/{payment.id}/refund/",
            headers={"Authorization": f"Bearer {access_token}"},
        )

    assert response.status_code == 400, "User should receive 400."
    assert (
        expected_detail in response.json()["detail"]
    ), f"Unexpected error message: {response.json()['detail']}"


@pytest.mark.asyncio
async def test_refund_payment_returns_200_successfully_for_admin(
    client,
    db_session,
    jwt_manager,
    seed_user_groups,
):
    """
    Verify that an admin can successfully refund a payment,
    creating a refund and updating the payment and order statuses.
    Verify that the data for the notification email is correct.
    """
    stmt = select(UserGroupModel).where(UserGroupModel.name == UserGroupEnum.ADMIN)
    result = await db_session.execute(stmt)
    admin_group = result.scalar_one_or_none()
    assert admin_group is not None, "Default admin group should exist."

    stmt = select(UserGroupModel).where(UserGroupModel.name == UserGroupEnum.USER)
    result = await db_session.execute(stmt)
    user_group = result.scalar_one_or_none()
    assert user_group is not None, "Default user group should exist."

    admin = UserModel.create(
        email="testadmin@example.com",
        raw_password="StrongPassword123!",
        group_id=admin_group.id,
    )
    admin.is_active = True

    user = UserModel.create(
        email="testuser@example.com",
        raw_password="StrongPassword123!",
        group_id=user_group.id,
    )
    user.is_active = True
    db_session.add_all((admin, user))
    await db_session.commit()

    admin_email = admin.email

    amount = Decimal(1700) / Decimal("100")
    order = OrderModel(
        user_id=user.id,
        status=StatusOrderEnum.PAID,
        total_amount=amount,
    )
    db_session.add(order)
    await db_session.commit()

    payment = PaymentModel(
        user_id=user.id,
        order_id=order.id,
        status=StatusPaymentEnum.SUCCESSFUL,
        amount=amount,
        external_payment_id="pay_int_17"
    )
    db_session.add(payment)
    await db_session.commit()

    fake_refund = {
        "payment_intent": "pay_int_17",
        "amount": int(amount * 100),
        "currency": "usd",
        "status": StatusRefundEnum.SUCCEEDED
    }
    payment_id = payment.id

    email_sender_mock = AsyncMock()
    app.dependency_overrides[get_accounts_email_notificator] = lambda: email_sender_mock

    with patch("src.routes.payments.stripe.Refund.create_async", return_value=fake_refund):
        access_token = jwt_manager.create_access_token({"user_id": admin.id})
        response = await client.post(
            f"/api/v1/cinema/payments/{payment_id}/refund/",
            headers={"Authorization": f"Bearer {access_token}"},
        )

    assert response.status_code == 200, "User should receive 200."

    db_session.expire_all()

    stmt_refund = (select(RefundModel).where(RefundModel.payment_id == payment_id,
        RefundModel.payment_intent == fake_refund["payment_intent"]))
    result = await db_session.execute(stmt_refund)
    refund_payment = result.scalar_one_or_none()
    assert refund_payment is not None, "Refund payment should exist in the database."

    stmt_payment = select(PaymentModel).options(selectinload(PaymentModel.order)).where(
        PaymentModel.id == payment_id, PaymentModel.external_payment_id == "pay_int_17"
    )
    result = await db_session.execute(stmt_payment)
    payment_record = result.scalar_one_or_none()
    assert payment_record is not None, "Payment should exist in the database."

    assert (
        refund_payment.payment_id == payment_id
    ), "Refund payment_id should match the original payment."

    assert (
        refund_payment.payment_intent == fake_refund["payment_intent"]
    ), "Refund payment_intent should match the Stripe refund."

    assert (
        refund_payment.refund_amount == fake_refund["amount"]
    ), "Refund amount should match the Stripe refund amount."

    assert (
        refund_payment.currency == fake_refund["currency"]
    ), "Refund currency should match the Stripe refund currency."

    assert (
        refund_payment.status == fake_refund["status"]
    ), "Refund status should match the Stripe refund status."

    assert (
        payment_record.status == StatusPaymentEnum.REFUNDED
    ), "Payment should have REFUNDED status after successful refund."

    assert (
        payment_record.order.status == StatusOrderEnum.REFUNDED
    ), "Order should have REFUNDED status after successful payment refund."

    email_sender_mock.notify_order_payment_refund.assert_awaited_once_with(
        order_id=payment_record.order_id,
        refund_amount=refund_payment.refund_amount,
        currency=refund_payment.currency,
        email=admin_email,
    )
