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
async def test_get_all_payments_list_for_admin_returns_401_when_not_authenticated(client):
    """
    Verify that access is denied when the user is not authenticated.
    """

    response = await client.get("/api/v1/cinema/payments/admin/")

    assert (
        response.status_code == 401
    ), "Expected status code 401 for an unauthenticated user."

    assert (
        response.json()["detail"] == "Not authenticated"
    ), "Unexpected error message for an unauthenticated user."


@pytest.mark.asyncio
async def test_get_all_payments_list_for_admin_returns_401_for_invalid_access_token(client):
    """
    Verify that users with an invalid access token cannot access the endpoint.
    """
    response = await client.get(
        "/api/v1/cinema/payments/admin/",
        headers={"Authorization": f"Bearer invalid_access_token"},
    )

    assert (
        response.status_code == 401
    ), "Expected status code 401 for an invalid access token."

    assert (
        response.json()["detail"] == "Invalid token."
    ), "Unexpected error message for an invalid token."


@pytest.mark.asyncio
async def test_get_all_payments_list_for_admin_returns_401_when_authenticated_user_does_not_exist(
    client, jwt_manager
):
    """
    Verify that access is denied when the user does not exist.
    """
    access_token = jwt_manager.create_access_token({"user_id": 17})

    response = await client.get(
        "/api/v1/cinema/payments/admin/",
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert (
        response.status_code == 401
    ), "Expected status code 401 when the user does not exist."

    assert (
        response.json()["detail"] == "User does not exist."
    ), "Unexpected error message for a nonexistent user."


@pytest.mark.asyncio
async def test_get_all_payments_list_for_admin_returns_401_for_expired_access_token(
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
        "/api/v1/cinema/payments/admin/",
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert (
        response.status_code == 401
    ), "Expected status code 401 for token has expired."

    assert (
        response.json()["detail"] == "Token has expired."
    ), "Unexpected error message for token has expired."


@pytest.mark.asyncio
async def test_get_all_payments_list_for_admin_returns_403_for_authenticated_user(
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
    response = await client.get(
        "/api/v1/cinema/payments/admin/",
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert (
        response.status_code == 403
    ), "Authenticated user should receive 403 Forbidden."


@pytest.mark.asyncio
async def test_get_all_payments_list_for_admin_returns_403_for_moderator_user(
    client, db_session, jwt_manager, seed_user_groups
):
    """
    Verify that moderator user cannot access the endpoint.
    """
    stmt = select(UserGroupModel).where(UserGroupModel.name == UserGroupEnum.MODERATOR)
    result = await db_session.execute(stmt)
    moderator_group = result.scalar_one_or_none()
    assert moderator_group is not None, "Default moderator user group should exist."

    moderator = UserModel.create(
        email="testmoderatoruser@example.com",
        raw_password="StrongPassword123!",
        group_id=moderator_group.id,
    )
    moderator.is_active = True
    db_session.add(moderator)
    await db_session.commit()

    access_token = jwt_manager.create_access_token({"user_id": moderator.id})
    response = await client.get(
        "/api/v1/cinema/payments/admin/",
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert (
        response.status_code == 403
    ), "Authenticated user should receive 403 Forbidden."


@pytest.mark.asyncio
async def test_get_all_payments_list_for_admin_returns_200_for_admin_user(
    client, db_session, jwt_manager, seed_user_groups
):
    """
    Verify that admin user can access the endpoint.
    """
    stmt = select(UserGroupModel).where(UserGroupModel.name == UserGroupEnum.ADMIN)
    result = await db_session.execute(stmt)
    admin_group = result.scalar_one_or_none()
    assert admin_group is not None, "Default admin user group should exist."

    admin = UserModel.create(
        email="testadmin@example.com",
        raw_password="StrongPassword123!",
        group_id=admin_group.id,
    )
    admin.is_active = True
    db_session.add(admin)
    await db_session.commit()

    access_token = jwt_manager.create_access_token({"user_id": admin.id})
    response = await client.get(
        "/api/v1/cinema/payments/admin/",
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert (
        response.status_code == 200
    ), "Admin user should receive 200."


@pytest.mark.asyncio
async def test_get_all_payments_list_for_admin_returns_200_success_admin_can_get_all_users_payments(
    client, db_session, jwt_manager, seed_user_groups,
):
    """
    Verify that an admin can retrieve all users' payments with all status.
    Check that it returns correct count payments in response.
    Check that admin can see all user's payments.
    Check that each payment in the response matches the fields defined in `PaymentListSchema`.
    """

    stmt = select(UserGroupModel).where(UserGroupModel.name == UserGroupEnum.ADMIN)
    result = await db_session.execute(stmt)
    admin_group = result.scalar_one_or_none()
    assert admin_group is not None, "Default admin user group should exist."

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

    user_1 = UserModel.create(
        email="testuser_1@example.com",
        raw_password="StrongPassword123!",
        group_id=user_group.id,
    )
    user_1.is_active = True

    user_2 = UserModel.create(
        email="testuser_2@example.com",
        raw_password="StrongPassword123!",
        group_id=user_group.id,
    )
    user_2.is_active = True

    db_session.add_all((admin, user_1, user_2))
    await db_session.commit()

    payment_1 = PaymentModel(
        user_id=user_1.id,
        order_id=1,
        status=StatusPaymentEnum.SUCCESSFUL,
        amount=Decimal(17),
        external_payment_id="pay_int_17",
    )

    payment_2 = PaymentModel(
        user_id=user_2.id,
        order_id=2,
        status=StatusPaymentEnum.CANCELED,
        amount=Decimal(18),
        external_payment_id="pay_int_18",
    )

    payment_3 = PaymentModel(
        user_id=user_2.id,
        order_id=3,
        status=StatusPaymentEnum.REFUNDED,
        amount=Decimal(18),
        external_payment_id="pay_int_19",
    )

    db_session.add_all((payment_1, payment_2, payment_3))
    await db_session.commit()

    stmt_count_payment = select(func.count(PaymentModel.id))
    result = await db_session.execute(stmt_count_payment)
    count_payment = result.scalar_one_or_none()

    assert count_payment > 0, "Count payment must be greater than 0."

    access_token = jwt_manager.create_access_token({"user_id": admin.id})
    response = await client.get(
        f"/api/v1/cinema/payments/admin/",
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert response.status_code == 200, "User should receive 200."
    response_data = response.json()

    expected_fields = {"id", "user_id", "order_id", "created_at", "status", "amount"}

    for payment in response_data["payments"]:
        assert (
            set(payment.keys()) == expected_fields
        ), f"Payment fields do not match schema. Expected: {expected_fields}, but got: {set(payment.keys())}"

    assert (
            len(response_data["payments"]) == count_payment
    ), "Length orders should be equal count_payment."
