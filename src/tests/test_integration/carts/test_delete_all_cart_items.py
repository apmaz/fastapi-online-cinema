from datetime import timedelta

import pytest
from sqlalchemy import select, func

from src.models import (
    MovieModel,
    CartModel,
    CartItemModel,
    UserGroupModel,
    UserGroupEnum,
    UserModel,
)


@pytest.mark.asyncio
async def test_delete_all_cart_items_returns_401_when_not_authenticated(client):
    """
    Verify that access is denied when the user is not authenticated.
    """

    response = await client.delete("/api/v1/cinema/carts/items/")

    assert (
        response.status_code == 401
    ), "Expected status code 401 for an unauthenticated user."

    assert (
        response.json()["detail"] == "Not authenticated"
    ), "Unexpected error message for an unauthenticated user."


@pytest.mark.asyncio
async def test_delete_all_cart_items_returns_401_for_invalid_access_token(client):
    """
    Verify that users with an invalid access token cannot access the endpoint.
    """
    response = await client.delete(
        "/api/v1/cinema/carts/items/",
        headers={"Authorization": f"Bearer invalid_access_token"},
    )

    assert (
        response.status_code == 401
    ), "Expected status code 401 for an invalid access token."

    assert (
        response.json()["detail"] == "Invalid token."
    ), "Unexpected error message for an invalid token."


@pytest.mark.asyncio
async def test_delete_all_cart_items_returns_401_when_authenticated_user_does_not_exist(
    client, jwt_manager
):
    """
    Verify that access is denied when the user does not exist.
    """
    access_token = jwt_manager.create_access_token({"user_id": 17})

    response = await client.delete(
        "/api/v1/cinema/carts/items/",
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert (
        response.status_code == 401
    ), "Expected status code 401 when the user does not exist."

    assert (
        response.json()["detail"] == "User does not exist."
    ), "Unexpected error message for a nonexistent user."


@pytest.mark.asyncio
async def test_delete_all_cart_items_returns_401_for_expired_access_token(
    client,
    jwt_manager,
):
    """
    Verify that users with an expired access token cannot access the endpoint.
    """
    access_token = jwt_manager.create_access_token(
        {"user_id": 17}, expires_delta=timedelta(days=-1)
    )
    response = await client.delete(
        "/api/v1/cinema/carts/items/",
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert (
        response.status_code == 401
    ), "Expected status code 401 for token has expired."

    assert (
        response.json()["detail"] == "Token has expired."
    ), "Unexpected error message for token has expired."


@pytest.mark.asyncio
async def test_delete_all_cart_items_returns_204_success_but_no_remove_cart(
    client, db_session, jwt_manager, seed_user_groups, seed_database
):
    """
    Verify that all cart items from cart be deleted and check existing the cart after deleting all cart items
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

    stmt = select(MovieModel).limit(5)
    result = await db_session.execute(stmt)
    movies_user = result.scalars().all()

    cart_user = CartModel(user_id=user.id)
    db_session.add(cart_user)
    await db_session.commit()

    for movie in movies_user:
        cart_item = CartItemModel(cart_id=cart_user.id, movie_id=movie.id)
        db_session.add(cart_item)

    await db_session.commit()

    access_token = jwt_manager.create_access_token({"user_id": user.id})
    response = await client.delete(
        "/api/v1/cinema/carts/items/",
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert response.status_code == 204, "User should receive 204."

    stmt = (
        select(CartItemModel)
        .join(CartModel)
        .where(CartModel.user_id == user.id)
    )
    result = await db_session.execute(stmt)
    cart_items = result.scalars().all()

    assert not cart_items, "Cart_items should be empty list"

    stmt = select(CartModel).where(CartModel.user_id == user.id)
    result = await db_session.execute(stmt)
    cart = result.scalar_one_or_none()

    assert cart is not None, "User cart should exist after deleting all cart items"


@pytest.mark.asyncio
async def test_delete_all_cart_items_returns_204_when_cart_is_empty(
    client, db_session, jwt_manager, seed_user_groups
):
    """
    Verify that the endpoint returns a 204 status code if the cart items not existing in cart.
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

    cart_user = CartModel(user_id=user.id)
    db_session.add(cart_user)
    await db_session.commit()

    access_token = jwt_manager.create_access_token({"user_id": user.id})
    response = await client.delete(
        "/api/v1/cinema/carts/items/",
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert response.status_code == 204, "User should receive 204."


@pytest.mark.asyncio
async def test_delete_all_carts_items_returns_204_does_not_delete_other_users_items(
    client, db_session, jwt_manager, seed_user_groups, seed_database
):
    """
    Verify that an authenticated user can delete only their own cart items.
    """
    stmt = select(UserGroupModel).where(UserGroupModel.name == UserGroupEnum.USER)
    result = await db_session.execute(stmt)
    user_group = result.scalar_one_or_none()
    assert user_group is not None, "Default user group should exist."

    current_user = UserModel.create(
        email="testcurrentuser@example.com",
        raw_password="StrongPassword123!",
        group_id=user_group.id,
    )
    current_user.is_active = True

    user = UserModel.create(
        email="testuser@example.com",
        raw_password="StrongPassword123!",
        group_id=user_group.id,
    )
    user.is_active = True

    db_session.add_all((current_user, user))
    await db_session.commit()

    stmt = select(MovieModel).limit(3)
    result = await db_session.execute(stmt)
    movies_current_user = result.scalars().all()

    stmt = select(MovieModel).offset(3).limit(7)
    result = await db_session.execute(stmt)
    movies_user = result.scalars().all()

    cart_current_user = CartModel(user_id=current_user.id)
    cart_user = CartModel(user_id=user.id)
    db_session.add_all((cart_current_user, cart_user))
    await db_session.commit()

    for movie in movies_current_user:
        cart_item = CartItemModel(cart_id=cart_current_user.id, movie_id=movie.id)
        db_session.add(cart_item)

    for movie in movies_user:
        cart_item = CartItemModel(cart_id=cart_user.id, movie_id=movie.id)
        db_session.add(cart_item)

    await db_session.commit()

    stmt = select(func.count(CartItemModel.id)).where(
        CartItemModel.cart_id == cart_current_user.id
    )
    result = await db_session.execute(stmt)
    count_cart_items_current_user_before = result.scalar_one()

    stmt = select(func.count(CartItemModel.id)).where(
        CartItemModel.cart_id == cart_user.id
    )
    result = await db_session.execute(stmt)
    count_cart_items_user_before = result.scalar_one()

    assert count_cart_items_user_before == len(movies_user)
    assert count_cart_items_current_user_before == len(movies_current_user)

    access_token = jwt_manager.create_access_token({"user_id": current_user.id})
    response = await client.delete(
        "/api/v1/cinema/carts/items/",
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert response.status_code == 204, "User should receive 204."

    stmt = select(func.count(CartItemModel.id)).where(
        CartItemModel.cart_id == cart_current_user.id
    )
    result = await db_session.execute(stmt)
    count_cart_items_current_user_after = result.scalar_one()

    stmt = select(func.count(CartItemModel.id)).where(
        CartItemModel.cart_id == cart_user.id
    )
    result = await db_session.execute(stmt)
    count_cart_items_user_after = result.scalar_one()

    assert count_cart_items_user_before == count_cart_items_user_after, "Count should be the same."
    assert count_cart_items_current_user_before != count_cart_items_current_user_after, "Count should not be the same."
    assert count_cart_items_current_user_after == 0, "Count current user should be equal to 0."
