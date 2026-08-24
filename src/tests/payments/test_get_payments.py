from datetime import timedelta
from decimal import Decimal

import pytest
from sqlalchemy import select, func

from src.models import (
    UserGroupModel,
    UserGroupEnum,
    UserModel,
    PaymentModel,
    StatusPaymentEnum
)


@pytest.mark.asyncio
async def test_get_payments_list_returns_401_when_not_authenticated(client):
    """
    Verify that access is denied when the user is not authenticated.
    """

    response = await client.get("/api/v1/cinema/payments/")

    assert (
        response.status_code == 401
    ), "Expected status code 401 for an unauthenticated user."

    assert (
        response.json()["detail"] == "Not authenticated"
    ), "Unexpected error message for an unauthenticated user."


@pytest.mark.asyncio
async def test_get_payments_list_returns_401_for_invalid_access_token(client):
    """
    Verify that users with an invalid access token cannot access the endpoint.
    """
    response = await client.get(
        "/api/v1/cinema/payments/",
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
async def test_get_payments_list_returns_401_when_authenticated_user_does_not_exist(
    client, jwt_manager
):
    """
    Verify that access is denied when the user does not exist.
    """
    access_token = jwt_manager.create_access_token({"user_id": 17})

    response = await client.get(
        "/api/v1/cinema/payments/",
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert (
        response.status_code == 401
    ), "Expected status code 401 when the user does not exist."

    assert (
        response.json()["detail"] == "User does not exist."
    ), "Unexpected error message for a nonexistent user."


@pytest.mark.asyncio
async def test_get_payments_list_returns_401_for_expired_access_token(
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
        "/api/v1/cinema/payments/",
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert (
        response.status_code == 401
    ), "Expected status code 401 for token has expired."

    assert (
        response.json()["detail"] == "Token has expired."
    ), "Unexpected error message for token has expired."


@pytest.mark.asyncio
async def test_get_payments_list_returns_200_success_user_can_get_only_own_payments(
    client, db_session, jwt_manager, seed_user_groups
):
    """
    Verify that the endpoint returns HTTP 200 and the authenticated user's payments.
    Check that it returns correct count payments in response.
    Check that current user can see only your own payments.
    Check that each order in the response matches the fields defined in `PaymentListSchema`.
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

    payment_1 = PaymentModel(
        user_id=current_user.id,
        order_id=1,
        status=StatusPaymentEnum.SUCCESSFUL,
        amount=Decimal(17),
        external_payment_id="pay_int_17",
    )
    payment_2 = PaymentModel(
        user_id=current_user.id,
        order_id=1,
        status=StatusPaymentEnum.CANCELED,
        amount=Decimal(18),
        external_payment_id="pay_int_18",
    )
    payment_3 = PaymentModel(
        user_id=current_user.id,
        order_id=1,
        status=StatusPaymentEnum.REFUNDED,
        amount=Decimal(19),
        external_payment_id="pay_int_19",
    )

    payment_4 = PaymentModel(
        user_id=user.id,
        order_id=2,
        status=StatusPaymentEnum.SUCCESSFUL,
        amount=Decimal(20),
        external_payment_id="pay_int_20",
    )

    db_session.add_all((payment_1, payment_2, payment_3, payment_4))
    await db_session.commit()

    access_token = jwt_manager.create_access_token({"user_id": current_user.id})
    response = await client.get(
        f"/api/v1/cinema/payments/",
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert response.status_code == 200, "User should receive 200."
    response_data = response.json()

    stmt = select(func.count(PaymentModel.id))
    result = await db_session.execute(stmt)
    count_all_payment_in_db = result.scalar_one_or_none()

    stmt = select(func.count(PaymentModel.id)).where(
        PaymentModel.user_id == current_user.id
    )
    result = await db_session.execute(stmt)
    count_current_user_payments = result.scalar_one_or_none()

    assert (
            count_all_payment_in_db > count_current_user_payments
    ), "Count of all payments in the database must be greater than the count of payment for the current user"
    assert (
            len(response_data["payments"]) == count_current_user_payments
    ), f"Expected {count_current_user_payments} payment(s) in the response, but got a different count"

    for payment in response_data["payments"]:
        assert payment["user_id"] == current_user.id, "Id should be the same"

    expected_fields = {"id", "user_id", "order_id", "created_at", "status", "amount"}

    for payment in response_data["payments"]:
        assert (
                set(payment.keys()) == expected_fields
        ), f"Payments fields do not match schema. Expected: {expected_fields}, but got: {set(payment.keys())}"
