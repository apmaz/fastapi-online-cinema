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
async def test_get_orders_list_with_search_by_movie_name(
    client, db_session, jwt_manager, seed_database, seed_user_groups
):
    """
    Test that verifies searching order by movie name.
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
    movies_order_1 = result.scalars().first()
    assert movies_order_1, "Movie should exist in the database."

    stmt = select(MovieModel).offset(2).limit(3)
    result = await db_session.execute(stmt)
    movies_order_2 = result.scalars().all()
    assert movies_order_2, "Movie should exist in the database."

    order_1_total_amount = Decimal(movies_order_1.price)
    order_2_total_amount = Decimal(sum([movie.price for movie in movies_order_2]))

    order_1 = OrderModel(
        user_id=user.id,
        status=StatusOrderEnum.PENDING,
        total_amount=order_1_total_amount,
    )
    order_2 = OrderModel(
        user_id=user.id,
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

    searching_movie_name = movies_order_1.name
    access_token = jwt_manager.create_access_token({"user_id": user.id})
    response = await client.get(
        f"api/v1/cinema/orders/?movie_name={searching_movie_name}",
        headers={"Authorization": f"Bearer {access_token}"},
    )
    assert (
        response.status_code == 200
    ), f"Expected status code 200, but got {response.status_code}"

    response_data = response.json()

    assert len(response_data["orders"]) >= 1

    for order in response_data["orders"]:
        assert any(
            searching_movie_name.lower() in item["movie"]["name"].lower()
            for item in order["order_items"]
        )


@pytest.mark.asyncio
async def test_get_orders_list_with_search_by_create_at(
    client, db_session, jwt_manager, seed_database, seed_user_groups
):
    """
    Test that verifies searching order by create_at.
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

    access_token = jwt_manager.create_access_token({"user_id": user.id})
    response = await client.get(
        f"api/v1/cinema/orders/?created_at={searching_order_data}",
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
