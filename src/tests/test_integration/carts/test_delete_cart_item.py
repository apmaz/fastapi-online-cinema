from datetime import timedelta

import pytest
from sqlalchemy import select

from src.models import (
    CartModel,
    CartItemModel,
    UserGroupModel,
    UserGroupEnum,
    UserModel,
)


@pytest.mark.asyncio
async def test_delete_cart_item_returns_401_when_not_authenticated(client):
    """
    Verify that access is denied when the user is not authenticated.
    """

    response = await client.delete("/api/v1/cinema/carts/items/10/")

    assert (
        response.status_code == 401
    ), "Expected status code 401 for an unauthenticated user."

    assert (
        response.json()["detail"] == "Not authenticated"
    ), "Unexpected error message for an unauthenticated user."


@pytest.mark.asyncio
async def test_delete_cart_item_returns_401_for_invalid_access_token(client):
    """
    Verify that users with an invalid access token cannot access the endpoint.
    """
    response = await client.delete(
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
async def test_delete_cart_item_returns_401_when_authenticated_user_does_not_exist(
    client, jwt_manager
):
    """
    Verify that access is denied when the user does not exist.
    """
    access_token = jwt_manager.create_access_token({"user_id": 17})

    response = await client.delete(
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
async def test_delete_cart_item_returns_401_for_expired_access_token(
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
async def test_delete_cart_item_returns_404_when_movie_is_not_in_cart(
    client, db_session, jwt_manager, seed_user_groups
):
    """
    Verify that the endpoint returns a 404 status code if the movie is not in the user's cart.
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
    not_existing_movie_in_cart_id = 10

    response = await client.delete(
        url=f"/api/v1/cinema/carts/items/{not_existing_movie_in_cart_id}/",
        headers={"Authorization": f"Bearer {access_token}"},
    )

    response_data = response.json()

    assert response.status_code == 404, "User should receive 404."
    assert response_data["detail"] == "Cart item with the given movie ID was not found."


@pytest.mark.asyncio
async def test_delete_cart_item_returns_204_success(
    client, db_session, jwt_manager, seed_user_groups
):
    """
    Verify that the endpoint returns a 204 status code if the movie
    will be deleted from the user's cart.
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

    user_id = user.id
    movie_id = 10

    cart = CartModel(user_id=user_id)
    db_session.add(cart)
    await db_session.commit()

    cart_item = CartItemModel(cart_id=cart.id, movie_id=movie_id)
    db_session.add(cart_item)
    await db_session.commit()

    access_token = jwt_manager.create_access_token({"user_id": user.id})

    response = await client.delete(
        url=f"/api/v1/cinema/carts/items/{movie_id}/",
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert response.status_code == 204, "User should receive 204."
