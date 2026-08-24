import datetime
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
async def test_get_all_payments_list_for_admin_with_search_payment_by_user_id(
    client,
    db_session,
    jwt_manager,
    seed_user_groups,
):
    """
    Test that verifies searching payment by user id.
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
        user_id=user_1.id,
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

    stmt_count_payment = select(func.count(PaymentModel.id)).where(PaymentModel.user_id==user_1.id)
    result = await db_session.execute(stmt_count_payment)
    count_payment_user_1 = result.scalar_one_or_none()

    searching_user_id = user_1.id
    access_token = jwt_manager.create_access_token({"user_id": admin.id})
    response = await client.get(
        f"api/v1/cinema/payments/admin/?user_id={searching_user_id}",
        headers={"Authorization": f"Bearer {access_token}"},
    )
    assert (
        response.status_code == 200
    ), f"Expected status code 200, but got {response.status_code}"

    response_data = response.json()
    print(response_data)

    assert len(response_data["payments"]) == count_payment_user_1, "Length payments should equal count_paymen_user_1"

    for payment in response_data["payments"]:
        assert payment["user_id"] == searching_user_id, "Searching user id should be equal payment user id"


@pytest.mark.asyncio
async def test_get_all_payments_list_for_admin_with_search_by_create_at(
    client, db_session, jwt_manager, seed_user_groups
):
    """
    Test that verifies searching payment by create_at.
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
        created_at=datetime.datetime.now() - datetime.timedelta(days=2),
    )

    payment_2 = PaymentModel(
        user_id=user_1.id,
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

    searching_payment_data = payment_1.created_at.date()

    access_token = jwt_manager.create_access_token({"user_id": admin.id})
    response = await client.get(
        f"api/v1/cinema/payments/admin/?created_at={searching_payment_data}",
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert (
        response.status_code == 200
    ), f"Expected status code 200, but got {response.status_code}"

    response_data = response.json()
    assert len(response_data["payments"]) >= 1, "Length should be equal or greate then 1"

    for payment in response_data["payments"]:
        payment_data = datetime.datetime.fromisoformat(payment["created_at"]).date()
        assert searching_payment_data == payment_data, "Data should be equal"


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "searching_payment_status, another_payment_status",
    [
        (StatusPaymentEnum.SUCCESSFUL.value,StatusPaymentEnum.REFUNDED.value),
        (StatusPaymentEnum.CANCELED.value,StatusPaymentEnum.SUCCESSFUL.value),
        (StatusPaymentEnum.REFUNDED.value,StatusPaymentEnum.CANCELED.value),
    ],
)
async def test_get_all_payments_list_for_admin_search_by_status(
    client,
    db_session,
    jwt_manager,
    seed_user_groups,
    searching_payment_status,
    another_payment_status
):
    """
    Test that verifies searching payment by payment_status.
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
        status=searching_payment_status,
        amount=Decimal(17),
        external_payment_id="pay_int_17",
    )

    payment_2 = PaymentModel(
        user_id=user_1.id,
        order_id=2,
        status=another_payment_status,
        amount=Decimal(18),
        external_payment_id="pay_int_18",
    )
    db_session.add_all((payment_1, payment_2))
    await db_session.commit()

    access_token = jwt_manager.create_access_token({"user_id": admin.id})
    response = await client.get(
        f"api/v1/cinema/payments/admin/?payment_status={searching_payment_status}",
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert (
        response.status_code == 200
    ), f"Expected status code 200, but got {response.status_code}"

    response_data = response.json()
    assert len(response_data["payments"]) == 1, "Length should be equal 1"

    assert (
            response_data["payments"][0]["status"] == searching_payment_status
    ), "Payment status should be equal"
