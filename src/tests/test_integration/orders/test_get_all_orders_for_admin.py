from datetime import timedelta
from decimal import Decimal

import pytest
from sqlalchemy import select

from src.models import (
    UserGroupModel,
    UserGroupEnum,
    UserModel,
    MovieModel,
    OrderModel,
    StatusOrderEnum,
    OrderItemModel
)


@pytest.mark.asyncio
async def test_get_order_list_for_admin_returns_401_when_not_authenticated(client):
    """
    Verify that access is denied when the user is not authenticated.
    """

    response = await client.get("/api/v1/cinema/orders/admin/")

    assert (
        response.status_code == 401
    ), "Expected status code 401 for an unauthenticated user."

    assert (
        response.json()["detail"] == "Not authenticated"
    ), "Unexpected error message for an unauthenticated user."


@pytest.mark.asyncio
async def test_get_order_list_for_admin_returns_401_for_invalid_access_token(client):
    """
    Verify that users with an invalid access token cannot access the endpoint.
    """
    response = await client.get(
        "/api/v1/cinema/orders/admin/",
        headers={"Authorization": f"Bearer invalid_access_token"},
    )

    assert (
        response.status_code == 401
    ), "Expected status code 401 for an invalid access token."

    assert (
        response.json()["detail"] == "Invalid token."
    ), "Unexpected error message for an invalid token."


@pytest.mark.asyncio
async def test_test_get_order_list_for_admin_returns_401_when_authenticated_user_does_not_exist(
    client, jwt_manager
):
    """
    Verify that access is denied when the user does not exist.
    """
    access_token = jwt_manager.create_access_token({"user_id": 17})

    response = await client.get(
        "/api/v1/cinema/orders/admin/",
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert (
        response.status_code == 401
    ), "Expected status code 401 when the user does not exist."

    assert (
        response.json()["detail"] == "User does not exist."
    ), "Unexpected error message for a nonexistent user."


@pytest.mark.asyncio
async def test_get_order_list_for_admin_returns_401_for_expired_access_token(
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
        "/api/v1/cinema/orders/admin/",
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert (
        response.status_code == 401
    ), "Expected status code 401 for token has expired."

    assert (
        response.json()["detail"] == "Token has expired."
    ), "Unexpected error message for token has expired."


@pytest.mark.asyncio
async def test_get_order_list_for_admin_returns_403_for_authenticated_user(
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
        "/api/v1/cinema/orders/admin/",
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert (
        response.status_code == 403
    ), "Authenticated user should receive 403 Forbidden."


@pytest.mark.asyncio
async def test_get_order_list_for_admin_returns_403_for_moderator_user(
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
        "/api/v1/cinema/orders/admin/",
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert (
        response.status_code == 403
    ), "Authenticated user should receive 403 Forbidden."


@pytest.mark.asyncio
async def test_get_order_list_for_admin_returns_200_for_admin_user(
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
        "/api/v1/cinema/orders/admin/",
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert (
        response.status_code == 200
    ), "Authenticated user should receive 200."


@pytest.mark.asyncio
async def test_get_orders_list_returns_200_success_admin_can_get_all_users_orders(
    client, db_session, jwt_manager, seed_user_groups, seed_database
):
    """
    Verify that an admin can retrieve all users' orders.
    Check that it returns correct count orders in response.
    Check that admin can see all user's orders.
    Check that each order in the response matches the fields defined in `OrderListSchema`.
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
        email="testuser@example.com",
        raw_password="StrongPassword123!",
        group_id=user_group.id,
    )
    user.is_active = True

    db_session.add_all((admin, user))
    await db_session.commit()

    stmt = select(MovieModel).limit(1)
    result = await db_session.execute(stmt)
    movie = result.scalar_one_or_none()
    assert movie is not None, "Movie should exist in the database."

    order = OrderModel(user_id=user.id, status=StatusOrderEnum.PENDING, total_amount=movie.price)
    db_session.add(order)
    await db_session.commit()

    order_item = OrderItemModel(movie_id=movie.id, order_id=order.id, price_at_order=movie.price)
    db_session.add(order_item)
    await db_session.commit()

    access_token = jwt_manager.create_access_token({"user_id": admin.id})
    response = await client.get(
        f"/api/v1/cinema/orders/admin/",
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert response.status_code == 200, "User should receive 200."
    response_data = response.json()

    expected_fields = {"id", "user_id", "created_at", "status", "order_items"}

    for order in response_data["orders"]:
        assert (
            set(order.keys()) == expected_fields
        ), f"Order fields do not match schema. Expected: {expected_fields}, but got: {set(order.keys())}"

    assert len(response_data["orders"]) == 1, "Length orders should be one."
    assert response_data["orders"][0]["user_id"] == user.id, "Order user id should be equal user.id"
    assert len(response_data["orders"][0]["order_items"]) == 1, "Length order items should be one."
    assert (
            response_data["orders"][0]["order_items"][0]["movie_id"] == movie.id), \
        "Response order's movie id should be equal movie.id"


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
async def test_get_orders_list_with_search_by_payment_status(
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

    access_token = jwt_manager.create_access_token({"user_id": user.id})
    response = await client.get(
        f"api/v1/cinema/orders/?payment_status={searching_order_payment_status}",
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert (
        response.status_code == 200
    ), f"Expected status code 200, but got {response.status_code}"

    response_data = response.json()
    assert len(response_data["orders"]) == 1, "Length should be equal 1"

    assert response_data["orders"][0]["status"] == searching_order_payment_status, "Order payment status should be equal"
