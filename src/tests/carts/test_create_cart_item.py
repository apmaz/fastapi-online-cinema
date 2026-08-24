import datetime
from datetime import timedelta
from unittest.mock import patch

import pytest
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError

from src.models import (
    MovieModel,
    CartModel,
    CartItemModel,
    OrderItemModel,
    OrderModel,
    StatusOrderEnum,
    UserGroupModel,
    UserGroupEnum,
    UserModel,
)


@pytest.mark.asyncio
async def test_create_cart_item_returns_401_when_not_authenticated(client):
    """
    Verify that access is denied when the user is not authenticated.
    """

    response = await client.post("/api/v1/cinema/carts/items/10/")

    assert (
        response.status_code == 401
    ), "Expected status code 401 for an unauthenticated user."

    assert (
        response.json()["detail"] == "Not authenticated"
    ), "Unexpected error message for an unauthenticated user."


@pytest.mark.asyncio
async def test_create_cart_item_returns_401_for_invalid_access_token(client):
    """
    Verify that users with an invalid access token cannot access the endpoint.
    """
    response = await client.post(
        "/api/v1/cinema/carts/items/10/",
        headers={"Authorization": f"Bearer invalid_access_token"},
    )

    assert (
        response.status_code == 401
    ), "Expected status code 401 for an invalid access token."

    assert (
        response.json()["detail"] == "Invalid token."
    ), "Unexpected error message for an invalid token."


@pytest.mark.asyncio
async def test_create_cart_item_returns_401_when_authenticated_user_does_not_exist(
    client, jwt_manager
):
    """
    Verify that access is denied when the user does not exist.
    """
    access_token = jwt_manager.create_access_token({"user_id": 17})

    response = await client.post(
        "/api/v1/cinema/carts/items/10/",
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert (
        response.status_code == 401
    ), "Expected status code 401 when the user does not exist."

    assert (
        response.json()["detail"] == "User does not exist."
    ), "Unexpected error message for a nonexistent user."


@pytest.mark.asyncio
async def test_create_cart_item_returns_401_for_expired_access_token(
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
        "/api/v1/cinema/carts/items/10/",
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert (
        response.status_code == 401
    ), "Expected status code 401 for token has expired."

    assert (
        response.json()["detail"] == "Token has expired."
    ), "Unexpected error message for token has expired."


@pytest.mark.asyncio
async def test_create_cart_item_returns_404_when_movie_not_found(
    client, db_session, jwt_manager, seed_user_groups
):
    """
    Verify that the user receives a 404 error if a movie with the given id not found.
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
    not_existing_movie_id = 10

    response = await client.post(
        url=f"/api/v1/cinema/carts/items/{not_existing_movie_id}/",
        headers={"Authorization": f"Bearer {access_token}"},
    )

    response_data = response.json()

    assert response.status_code == 404, "User should receive 404."
    assert response_data["detail"] == "Movie with the given ID was not found."


@pytest.mark.asyncio
async def test_create_cart_item_returns_200_when_user_does_not_have_cart(
    client, db_session, jwt_manager, seed_user_groups, seed_database
):
    """
    Verify that the cart will be created if the user does not have one yet.
    """
    stmt = select(UserGroupModel).where(UserGroupModel.name == UserGroupEnum.USER)
    result = await db_session.execute(stmt)
    user_group = result.scalar_one_or_none()
    assert user_group is not None, "Default user group should exist."

    stmt = select(MovieModel).limit(1)
    result = await db_session.execute(stmt)
    movie = result.scalar_one_or_none()
    assert movie is not None, "Movie should exist in the database."

    user = UserModel.create(
        email="testuser@example.com",
        raw_password="StrongPassword123!",
        group_id=user_group.id,
    )
    user.is_active = True
    db_session.add(user)
    await db_session.commit()

    movie_id = movie.id
    user_id = user.id
    access_token = jwt_manager.create_access_token({"user_id": user_id})

    stmt_cart = select(CartModel).where(CartModel.user_id == user_id)
    result = await db_session.execute(stmt_cart)
    cart_record_before = result.scalar_one_or_none()
    assert cart_record_before is None, "Cart should not exist in the database."

    response = await client.post(
        url=f"/api/v1/cinema/carts/items/{movie_id}/",
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert response.status_code == 200, "User should receive 200."
    response_data = response.json()

    stmt_cart = select(CartModel).where(CartModel.user_id == user_id)
    result = await db_session.execute(stmt_cart)
    cart_record_after = result.scalar_one_or_none()
    assert cart_record_after is not None, "Cart should exist in the database."
    assert response_data["cart_id"] == cart_record_after.id, "Cart ID should match"


@pytest.mark.asyncio
async def test_create_cart_item_returns_200_when_user_cart_already_exists(
    client, db_session, jwt_manager, seed_user_groups, seed_database
):
    """
    Verify that a new cart is not created if the user already has one.
    """
    stmt = select(UserGroupModel).where(UserGroupModel.name == UserGroupEnum.USER)
    result = await db_session.execute(stmt)
    user_group = result.scalar_one_or_none()
    assert user_group is not None, "Default user group should exist."

    stmt = select(MovieModel).limit(1)
    result = await db_session.execute(stmt)
    movie = result.scalar_one_or_none()
    assert movie is not None, "Movie should exist in the database."

    user = UserModel.create(
        email="testuser@example.com",
        raw_password="StrongPassword123!",
        group_id=user_group.id,
    )
    user.is_active = True
    db_session.add(user)
    await db_session.commit()

    movie_id = movie.id
    user_id = user.id

    cart = CartModel(user_id=user_id)
    db_session.add(cart)
    await db_session.commit()

    access_token = jwt_manager.create_access_token({"user_id": user_id})
    cart_record_before_id = cart.id

    response = await client.post(
        url=f"/api/v1/cinema/carts/items/{movie_id}/",
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert response.status_code == 200, "User should receive 200."
    response_data = response.json()

    stmt_cart = select(CartModel).where(CartModel.user_id == user_id)
    result = await db_session.execute(stmt_cart)
    cart_record_after = result.scalar_one_or_none()
    assert cart_record_after is not None, "Cart should exist in the database."
    assert response_data["cart_id"] == cart_record_before_id, "Cart ID should match"
    assert cart_record_before_id == cart_record_after.id, "Cart ID should match"


@pytest.mark.asyncio
async def test_create_cart_item_returns_500_when_user_does_not_have_cart_commit_error(
    client, db_session, jwt_manager, seed_user_groups, seed_database
):
    """
    Validates that the endpoint returns a 500 status code and
    an appropriate error message during crating cart.
    """
    stmt = select(UserGroupModel).where(UserGroupModel.name == UserGroupEnum.USER)
    result = await db_session.execute(stmt)
    user_group = result.scalar_one_or_none()
    assert user_group is not None, "Default user group should exist."

    stmt = select(MovieModel).limit(1)
    result = await db_session.execute(stmt)
    movie = result.scalar_one_or_none()
    assert movie is not None, "Movie should exist in the database."

    user = UserModel.create(
        email="testuser@example.com",
        raw_password="StrongPassword123!",
        group_id=user_group.id,
    )
    user.is_active = True
    db_session.add(user)
    await db_session.commit()

    movie_id = movie.id
    user_id = user.id
    access_token = jwt_manager.create_access_token({"user_id": user_id})

    with patch("routes.carts.AsyncSession.commit", side_effect=SQLAlchemyError):
        response = await client.post(
            url=f"/api/v1/cinema/carts/items/{movie_id}/",
            headers={"Authorization": f"Bearer {access_token}"}
        )

    assert (
        response.status_code == 500
    ), "Expected status code 500 for database commit error."
    assert (
        response.json()["detail"] == "An error occurred during user's cart creating."
    ), "Unexpected error message for database commit error."

    stmt_cart = select(CartModel).where(CartModel.user_id == user_id)
    result = await db_session.execute(stmt_cart)
    cart_record = result.scalar_one_or_none()
    assert cart_record is  None, "Cart should not exist in the database."


@pytest.mark.asyncio
async def test_create_cart_item_returns_500_when_user_cart_already_exists_commit_error(
    client, db_session, jwt_manager, seed_user_groups, seed_database
):
    """
    Validates that the endpoint returns a 500 status code and
    an appropriate error message during crating cart item.
    """
    stmt = select(UserGroupModel).where(UserGroupModel.name == UserGroupEnum.USER)
    result = await db_session.execute(stmt)
    user_group = result.scalar_one_or_none()
    assert user_group is not None, "Default user group should exist."

    stmt = select(MovieModel).limit(1)
    result = await db_session.execute(stmt)
    movie = result.scalar_one_or_none()
    assert movie is not None, "Movie should exist in the database."

    user = UserModel.create(
        email="testuser@example.com",
        raw_password="StrongPassword123!",
        group_id=user_group.id,
    )
    user.is_active = True
    db_session.add(user)
    await db_session.commit()

    movie_id = movie.id
    user_id = user.id

    cart = CartModel(user_id=user_id)
    db_session.add(cart)
    await db_session.commit()

    access_token = jwt_manager.create_access_token({"user_id": user_id})

    with patch("routes.carts.AsyncSession.commit", side_effect=SQLAlchemyError):
        response = await client.post(
            url=f"/api/v1/cinema/carts/items/{movie_id}/",
            headers={"Authorization": f"Bearer {access_token}"}
        )

    assert (
        response.status_code == 500
    ), "Expected status code 500 for database commit error."
    assert (
        response.json()["detail"] == "An error occurred during user's cart item creating.",
    ), "Unexpected error message for database commit error."

    stmt_cart = select(CartItemModel).where(
        CartItemModel.movie_id == movie_id, CartItemModel.cart_id == cart.id)
    result = await db_session.execute(stmt_cart)
    cart_item = result.scalar_one_or_none()
    assert cart_item is  None, "Cart item should not exist in the database."


@pytest.mark.asyncio
async def test_create_cart_item_returns_200_success(
    client, db_session, jwt_manager, seed_user_groups, seed_database
):
    """
    Verify that a cart item is created successfully.
    """
    stmt = select(UserGroupModel).where(UserGroupModel.name == UserGroupEnum.USER)
    result = await db_session.execute(stmt)
    user_group = result.scalar_one_or_none()
    assert user_group is not None, "Default user group should exist."

    stmt = select(MovieModel).limit(1)
    result = await db_session.execute(stmt)
    movie = result.scalar_one_or_none()
    assert movie is not None, "Movie should exist in the database."

    user = UserModel.create(
        email="testuser@example.com",
        raw_password="StrongPassword123!",
        group_id=user_group.id,
    )
    user.is_active = True

    db_session.add(user)
    await db_session.commit()

    movie_id = movie.id
    user_id = user.id

    access_token = jwt_manager.create_access_token({"user_id": user_id})

    response = await client.post(
        url=f"/api/v1/cinema/carts/items/{movie_id}/",
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert response.status_code == 200, "User should receive 200."
    response_data = response.json()

    stmt_cart = select(CartModel).where(CartModel.user_id == user_id)
    result = await db_session.execute(stmt_cart)
    cart = result.scalar_one_or_none()
    assert cart is not None, "Cart should exist in the database."

    stmt_cart_item = (
        select(CartItemModel).where(
        CartItemModel.cart_id == cart.id,
        CartItemModel.movie_id == movie_id)
    )
    result = await db_session.execute(stmt_cart_item)
    cart_item_record = result.scalar_one_or_none()
    assert cart_item_record is not None, "Cart item should exist in the database."

    assert response_data["cart_id"] == cart.id, "Cart ID should match"
    assert response_data["movie_id"] == movie_id, "Movie ID should match"
    assert (
            datetime.datetime.fromisoformat(
                response_data["added_at"].replace("Z", "+00:00")
            ) == cart_item_record.added_at, "Added at field should match"
    )
    assert cart_item_record.cart_id == cart.id, "Cart ID should match"
    assert cart_item_record.movie_id == movie_id, "Movie ID should match"


@pytest.mark.asyncio
async def test_create_cart_item_returns_400_when_movie_already_purchased(
    client, db_session, jwt_manager, seed_user_groups, seed_database
):
    """
    Validates that the endpoint returns a 400 status code and an appropriate error message
    if the movie has already been purchased.
    """
    stmt = select(UserGroupModel).where(UserGroupModel.name == UserGroupEnum.USER)
    result = await db_session.execute(stmt)
    user_group = result.scalar_one_or_none()
    assert user_group is not None, "Default user group should exist."

    stmt = select(MovieModel).limit(1)
    result = await db_session.execute(stmt)
    movie = result.scalar_one_or_none()
    assert movie is not None, "Movie should exist in the database."

    user = UserModel.create(
        email="testuser@example.com",
        raw_password="StrongPassword123!",
        group_id=user_group.id,
    )
    user.is_active = True

    db_session.add(user)
    await db_session.commit()

    movie_id = movie.id
    user_id = user.id

    order = OrderModel(user_id=user.id, total_amount=movie.price, status = StatusOrderEnum.PAID)
    db_session.add(order)
    await db_session.commit()

    order_item = OrderItemModel(order_id=order.id, movie_id=movie_id, price_at_order=movie.price)
    db_session.add(order_item)
    await db_session.commit()

    access_token = jwt_manager.create_access_token({"user_id": user_id})

    response = await client.post(
        url=f"/api/v1/cinema/carts/items/{movie_id}/",
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert response.status_code == 400, "User should receive 400."
    response_data = response.json()
    assert response_data["detail"] == "Movie already purchased", "Unexpected error message"


@pytest.mark.asyncio
async def test_create_cart_item_returns_409_when_cart_item_already_exists(
    client, db_session, jwt_manager, seed_user_groups, seed_database
):
    """
    Verify that the endpoint returns a 409 status code and an appropriate error message
    if the cart item already exists..
    """
    stmt = select(UserGroupModel).where(UserGroupModel.name == UserGroupEnum.USER)
    result = await db_session.execute(stmt)
    user_group = result.scalar_one_or_none()
    assert user_group is not None, "Default user group should exist."

    stmt = select(MovieModel).limit(1)
    result = await db_session.execute(stmt)
    movie = result.scalar_one_or_none()
    assert movie is not None, "Movie should exist in the database."

    user = UserModel.create(
        email="testuser@example.com",
        raw_password="StrongPassword123!",
        group_id=user_group.id,
    )
    user.is_active = True

    db_session.add(user)
    await db_session.commit()

    movie_id = movie.id
    user_id = user.id

    cart = CartModel(user_id=user_id)
    db_session.add(cart)
    await db_session.commit()

    cart_item = CartItemModel(cart_id=cart.id, movie_id=movie_id)
    db_session.add(cart_item)
    await db_session.commit()

    access_token = jwt_manager.create_access_token({"user_id": user_id})

    response = await client.post(
        url=f"/api/v1/cinema/carts/items/{movie_id}/",
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert response.status_code == 409, "User should receive 409."
    response_data = response.json()
    assert response_data["detail"] == "This cart item already exists.", "Unexpected error message"
