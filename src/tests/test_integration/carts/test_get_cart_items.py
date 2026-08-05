from datetime import timedelta

import pytest
from sqlalchemy import select

from models import (
    UserGroupModel,
    UserGroupEnum,
    UserModel,
    MovieModel,
    CartModel,
    CartItemModel,
)


@pytest.mark.asyncio
async def test_list_cart_items_returns_401_when_not_authenticated(client):
    """
    Verify that access is denied when the user is not authenticated.
    """

    response = await client.get("/api/v1/cinema/carts/items/")

    assert (
        response.status_code == 401
    ), "Expected status code 401 for an unauthenticated user."

    assert (
        response.json()["detail"] == "Not authenticated"
    ), "Unexpected error message for an unauthenticated user."


@pytest.mark.asyncio
async def test_list_cart_items_returns_401_for_invalid_access_token(client):
    """
    Verify that users with an invalid access token cannot access the endpoint.
    """
    response = await client.get(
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
async def test_list_cart_items_returns_401_when_authenticated_user_does_not_exist(
    client, jwt_manager
):
    """
    Verify that access is denied when the user does not exist.
    """
    access_token = jwt_manager.create_access_token({"user_id": 17})

    response = await client.get(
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
async def test_list_cart_items_returns_401_for_expired_access_token(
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
async def test_list_cart_items_returns_200_receives_all_items_from_their_cart(
    client, db_session, jwt_manager, seed_user_groups, seed_database
):
    """
    Verify that an authenticated user receives all items from their cart.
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
    movies = result.scalars().all()

    cart = CartModel(user_id=user.id)
    db_session.add(cart)
    await db_session.commit()

    for movie in movies:
        cart_item = CartItemModel(cart_id=cart.id, movie_id=movie.id)
        db_session.add(cart_item)
    await db_session.commit()

    access_token = jwt_manager.create_access_token({"user_id": user.id})
    response = await client.get(
        f"/api/v1/cinema/carts/items/",
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert response.status_code == 200, "User should receive 200."
    response_data = response.json()

    assert len(response_data["items"]) == len(movies), f"Expected {len(movies)} but get {len(response_data['items'])}."

    expected_fields = ["id", "name", "price", "year", "genres"]
    for item in response_data["items"]:
        assert set(item.keys()) == set(expected_fields), \
            f"Cart item fields do not match schema. Expected: {expected_fields}, but got: {set(item.keys())}"

    expected_items = {(movie.name, movie.price,  movie.year) for movie in movies}
    actual_items = {(item["name"], item["price"], item["year"]) for item in response_data["items"]}

    assert expected_items == actual_items, f"Expected items {expected_items}, got {actual_items}"


@pytest.mark.asyncio
async def test_list_cart_items_returns_200_only_current_user_cart_items(
    client, db_session, jwt_manager, seed_user_groups, seed_database
):
    """
    Verify that an authenticated user receives only current user cart items.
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

    access_token = jwt_manager.create_access_token({"user_id": current_user.id})
    response = await client.get(
        f"/api/v1/cinema/carts/items/",
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert response.status_code == 200, "User should receive 200."
    response_data = response.json()

    assert len(response_data["items"]) == len(movies_current_user), f"Expected {len(movies_current_user)} but get {len(response_data['items'])}."

    expected_items = {(movie.name, movie.price,  movie.year) for movie in movies_current_user}
    actual_items = {(item["name"], item["price"], item["year"]) for item in response_data["items"]}

    assert expected_items == actual_items, f"Expected items {expected_items}, got {actual_items}"


@pytest.mark.asyncio
async def test_list_cart_items_returns_200_and_empty_items_list(
    client, db_session, jwt_manager, seed_user_groups, seed_database
):
    """
    Verify that an authenticated user receives empty list cart items if it does not exist.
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

    cart = CartModel(user_id=user.id)
    db_session.add(cart)
    await db_session.commit()

    access_token = jwt_manager.create_access_token({"user_id": user.id})
    response = await client.get(
        f"/api/v1/cinema/carts/items/",
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert response.status_code == 200, "User should receive 200."
    response_data = response.json()

    assert response_data["items"] == [] , "Items field should exist in response."
