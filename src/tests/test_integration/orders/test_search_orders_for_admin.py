import datetime
from decimal import Decimal

import pytest
from sqlalchemy import select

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
async def test_get_orders_list_for_admin_with_search_orders_by_user_id(
    client, db_session, jwt_manager, seed_database, seed_user_groups
):
    """
    Test that verifies searching order by user id.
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

    stmt = select(MovieModel).limit(1)
    result = await db_session.execute(stmt)
    movies_order_1 = result.scalars().first()
    assert movies_order_1, "Movie should exist in the database."

    stmt = select(MovieModel).offset(2).limit(3)
    result = await db_session.execute(stmt)
    movies_order_2 = result.scalars().all()
    assert movies_order_2, "Movie should exist in the database."

    order_1_total_amount = Decimal(movies_order_1.price)
    order_2_total_amount = Decimal(sum([movie.price for movie in movies_order_2]))

    order_1 = OrderModel(
        user_id=user_1.id,
        status=StatusOrderEnum.PENDING,
        total_amount=order_1_total_amount,
    )
    order_2 = OrderModel(
        user_id=user_2.id,
        status=StatusOrderEnum.PENDING,
        total_amount=order_2_total_amount,
    )

    db_session.add_all((order_1, order_2))
    await db_session.commit()

    order_1_item = OrderItemModel(
            movie_id=movies_order_1.id, order_id=order_1.id, price_at_order=movies_order_1.price
        )
    db_session.add(order_1_item)
    await db_session.commit()

    for movie in movies_order_2:
        order_2_item = OrderItemModel(
            movie_id=movie.id, order_id=order_2.id, price_at_order=movie.price
        )
        db_session.add(order_2_item)
    await db_session.commit()

    searching_user_id = user_1.id
    access_token = jwt_manager.create_access_token({"user_id": admin.id})
    response = await client.get(
        f"api/v1/cinema/orders/admin/?user_id={searching_user_id}",
        headers={"Authorization": f"Bearer {access_token}"},
    )
    assert (
        response.status_code == 200
    ), f"Expected status code 200, but got {response.status_code}"

    response_data = response.json()

    assert len(response_data["orders"]) >= 1, "Length should be more or equal one"

    for order in response_data["orders"]:
        assert order["user_id"] == searching_user_id, "Searching user id should be equal order user id"


@pytest.mark.asyncio
async def test_get_orders_list_for_admin_with_search_by_create_at(
    client, db_session, jwt_manager, seed_database, seed_user_groups
):
    """
    Test that verifies searching order by create_at.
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

    user = UserModel.create(
        email="testuser_1@example.com",
        raw_password="StrongPassword123!",
        group_id=user_group.id,
    )
    user.is_active = True

    db_session.add_all((admin, user))
    await db_session.commit()

    stmt = select(MovieModel).limit(1)
    result = await db_session.execute(stmt)
    movies_order_1 = result.scalars().first()
    assert movies_order_1, "Movie should exist in the database."

    order_1 = OrderModel(
        user_id=user.id,
        status=StatusOrderEnum.PENDING,
        total_amount=Decimal(17),
        created_at=datetime.datetime.now() - datetime.timedelta(days=2),
    )
    order_2 = OrderModel(
        user_id=user.id,
        status=StatusOrderEnum.PENDING,
        total_amount=Decimal(18),
    )

    db_session.add_all((order_1, order_2))
    await db_session.commit()

    order_1_item = OrderItemModel(
            movie_id=movies_order_1.id, order_id=order_1.id, price_at_order=movies_order_1.price
        )
    order_2_item = OrderItemModel(
        movie_id=movies_order_1.id,
        order_id=order_2.id,
        price_at_order=movies_order_1.price,
    )

    db_session.add_all((order_1_item, order_2_item))
    await db_session.commit()

    searching_order_data = order_1.created_at.date()

    access_token = jwt_manager.create_access_token({"user_id": admin.id})
    response = await client.get(
        f"api/v1/cinema/orders/admin/?created_at={searching_order_data}",
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert (
        response.status_code == 200
    ), f"Expected status code 200, but got {response.status_code}"

    response_data = response.json()
    assert len(response_data["orders"]) >= 1, "Length should be equal or greate then 1"

    for order in response_data["orders"]:
        order_data = datetime.datetime.fromisoformat(order["created_at"]).date()
        assert searching_order_data == order_data, "Data should be equal"


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "searching_order_payment_status, another_order_payment_status",
    [
        (StatusOrderEnum.PENDING.value, StatusOrderEnum.PAID.value),
        (StatusOrderEnum.PAID.value, StatusOrderEnum.PENDING.value),
        (StatusOrderEnum.CANCELED.value, StatusOrderEnum.PAID.value),
        (StatusOrderEnum.REFUNDED.value, StatusOrderEnum.PAID.value),

    ],
)
async def test_get_orders_list_for_admin_with_search_by_payment_status(
    client,
    db_session,
    jwt_manager,
    seed_database, seed_user_groups,
    searching_order_payment_status,
    another_order_payment_status
):
    """
    Test that verifies searching order by payment_status.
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

    user = UserModel.create(
        email="testuser_1@example.com",
        raw_password="StrongPassword123!",
        group_id=user_group.id,
    )
    user.is_active = True

    db_session.add_all((admin, user))
    await db_session.commit()

    stmt = select(MovieModel).limit(1)
    result = await db_session.execute(stmt)
    movies_order_1 = result.scalars().first()
    assert movies_order_1, "Movie should exist in the database."

    order_1 = OrderModel(
        user_id=user.id,
        status=searching_order_payment_status,
        total_amount=Decimal(17),
    )
    order_2 = OrderModel(
        user_id=user.id,
        status=another_order_payment_status,
        total_amount=Decimal(18),
    )

    db_session.add_all((order_1, order_2))
    await db_session.commit()

    order_1_item = OrderItemModel(
        movie_id=movies_order_1.id,
        order_id=order_1.id,
        price_at_order=movies_order_1.price,
    )
    order_2_item = OrderItemModel(
        movie_id=movies_order_1.id,
        order_id=order_2.id,
        price_at_order=movies_order_1.price,
    )

    db_session.add_all((order_1_item, order_2_item))
    await db_session.commit()

    access_token = jwt_manager.create_access_token({"user_id": admin.id})
    response = await client.get(
        f"api/v1/cinema/orders/admin/?payment_status={searching_order_payment_status}",
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert (
        response.status_code == 200
    ), f"Expected status code 200, but got {response.status_code}"

    response_data = response.json()
    assert len(response_data["orders"]) == 1, "Length should be equal 1"

    assert response_data["orders"][0]["status"] == searching_order_payment_status, "Order payment status should be equal"
