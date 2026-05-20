from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import HTTPBearer
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload
from starlette import status

from src.schemas import (
    CartItemListSchema,
    CartItemSchema,
    CartItemCreateResponseSchema,
)
from src.database.session_sqlite import get_sqlite_db as get_db
from src.models.movies import MovieModel
from src.models import UserModel, OrderItemModel, OrderModel
from src.models.carts import CartModel, CartItemModel
from src.security.permissions import AnyAuthenticatedUser

router = APIRouter()
oauth2_scheme = HTTPBearer()


@router.post(
    "/items/{movie_id}/",
    response_model=CartItemCreateResponseSchema,
    summary="Create a new cart item",
    description="Add movie to current user's cart",
    responses={
        400: {
            "description": "Bad request - Movie already purchased",
            "content": {
                "application/json": {"example": {"detail": "Movie already purchased."}}
            },
        },
        401: {
            "description": "Unauthorized - Token issues or user not found.",
            "content": {
                "application/json": {
                    "examples": {
                        "token_expired": {
                            "summary": "Token has expired.",
                            "value": {"detail": "Token has expired."},
                        },
                        "invalid_token": {
                            "summary": "Invalid token.",
                            "value": {"detail": "Invalid token."},
                        },
                        "user_not_found": {
                            "summary": "User does not exist.",
                            "value": {"detail": "User does not exist."},
                        },
                    }
                }
            },
        },
        403: {
            "description": "Forbidden - User does not have enough permissions.",
            "content": {
                "application/json": {"example": {"detail": "Not enough permissions."}}
            },
        },
        404: {
            "description": "Not Found - Movie with the given ID was not found.",
            "content": {
                "application/json": {
                    "example": {"detail": "Movie with the given ID was not found."}
                }
            },
        },
        409: {
            "description": "Conflict - This cart item already exists.",
            "content": {
                "application/json": {
                    "example": {"detail": "This cart item already exists."}
                }
            },
        },
        500: {
            "description": "Internal Server Error - An error occurred during user's cart or cart item creating.",
            "content": {
                "application/json": {
                    "examples": {
                        "An error occurred during user's cart creating.": {
                            "summary": "An error occurred during user's cart creating.",
                            "value": {
                                "detail": "An error occurred during user's cart creating."
                            },
                        },
                        "An error occurred during user's cart item creating.": {
                            "summary": "An error occurred during user's cart item creating.",
                            "value": {
                                "detail": "An error occurred during user's cart item creating."
                            },
                        },
                    }
                }
            },
        },
    },
)
async def create_cart_item(
    movie_id: int,
    current_user: UserModel = AnyAuthenticatedUser,
    db: AsyncSession = Depends(get_db),
) -> CartItemCreateResponseSchema:
    """
    Create a new cart item.

    Only authenticated users can perform this action.

    If the user does not have a cart yet, it will be created automatically.

    Args:
        movie_id (int): The unique identifier of the movie.
        current_user (UserModel): Authenticated user with required permissions.
        db (AsyncSession): The asynchronous database session.

    Returns:
        CartItemCreateResponseSchema: The newly created cart item's details.

    Raises:
        HTTPException:
            - 400 Bad Request if the movie already purchased.
            - 401 Unauthorized if token has expired or invalid or user does not exist.
            - 403 Forbidden - User does not have enough permissions.
            - 409 Conflict if a cart item with the same movie_id and user_id exists.
            - 500 Internal Server Error if an error occurs during cart or cart item creation.
    """
    stmt = select(MovieModel).where(MovieModel.id == movie_id)
    result = await db.execute(stmt)
    movie = result.scalar_one_or_none()

    if movie is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Movie with the given ID was not found.",
        )

    stmt = select(CartModel).where(CartModel.user_id == current_user.id)
    result = await db.execute(stmt)
    cart = result.scalar_one_or_none()

    if cart is None:
        try:
            cart = CartModel(
                user_id=current_user.id,
            )
            db.add(cart)
            await db.commit()
            await db.refresh(cart)
        except SQLAlchemyError as e:
            await db.rollback()
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="An error occurred during user's cart creating.",
            ) from e

    stmt = (
        select(OrderItemModel.movie_id)
        .join(OrderItemModel.order)
        .where(
            OrderModel.user_id == current_user.id,
            OrderModel.status == "paid",
            OrderItemModel.movie_id == movie_id,
        )
    )
    result = await db.execute(stmt)
    purchased = result.scalar_one_or_none()

    if purchased:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Movie already purchased",
        )

    stmt = select(CartItemModel).where(
        CartItemModel.movie_id == movie_id,
        CartItemModel.cart_id == cart.id,
    )
    result = await db.execute(stmt)
    cart_item = result.scalar_one_or_none()

    if cart_item:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This cart item already exists.",
        )
    try:
        cart_item = CartItemModel(
            movie_id=movie_id,
            cart_id=cart.id,
        )

        db.add(cart_item)
        await db.commit()
        await db.refresh(cart_item)
    except SQLAlchemyError as e:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An error occurred during user's cart item creating.",
        ) from e

    return CartItemCreateResponseSchema.model_validate(cart_item)


@router.get(
    "/items/",
    response_model=CartItemListSchema,
    summary="Get all cart items",
    description="Retrieve all cart items in user's cart",
    responses={
        401: {
            "description": "Unauthorized - Token issues or user not found.",
            "content": {
                "application/json": {
                    "examples": {
                        "token_expired": {
                            "summary": "Token has expired.",
                            "value": {"detail": "Token has expired."},
                        },
                        "invalid_token": {
                            "summary": "Invalid token.",
                            "value": {"detail": "Invalid token."},
                        },
                        "user_not_found": {
                            "summary": "User does not exist.",
                            "value": {"detail": "User does not exist."},
                        },
                    }
                }
            },
        },
        403: {
            "description": "Forbidden - User does not have enough permissions.",
            "content": {
                "application/json": {"example": {"detail": "Not enough permissions."}}
            },
        },
    },
)
async def get_cart_items(
    current_user: UserModel = AnyAuthenticatedUser,
    db: AsyncSession = Depends(get_db),
) -> CartItemListSchema:
    """
    Retrieve a list of all cart items from user's cart.

    Only authenticated users can perform this action.

    If the user does not have a cart yet, an empty list will be returned.

    Args:
        current_user (UserModel): Authenticated user with required permissions.
        db (AsyncSession): The asynchronous database session.

    Returns:
        CartItemListSchema: Returns a list of all cart items in user's cart.

    Raises:
        HTTPException:
            - 401 Unauthorized if token has expired or invalid or user does not exist.
            - 403 Forbidden - User does not have enough permissions.
    """
    stmt = select(CartModel).where(CartModel.user_id == current_user.id)
    result = await db.execute(stmt)
    cart = result.scalar_one_or_none()

    if cart is None:
        return CartItemListSchema(items=[])

    stmt = (
        select(MovieModel)
        .options(joinedload(MovieModel.genres))
        .join(CartItemModel)
        .where(CartItemModel.cart_id == cart.id)
    )
    result = await db.execute(stmt)
    movies = result.scalars().unique().all()

    movie_list = [CartItemSchema.model_validate(movie) for movie in movies]

    return CartItemListSchema(items=movie_list)


@router.delete(
    "/items/{movie_id}/",
    summary="Remove a cart item from user's cart",
    description="Remove a cart item by movie ID from user's cart",
    responses={
        401: {
            "description": "Unauthorized - Token has expired or Invalid token or User does not exist",
            "content": {
                "application/json": {
                    "examples": {
                        "token has expired": {
                            "summary": "Token has expired.",
                            "value": {"detail": "Token has expired"},
                        },
                        "Invalid token": {
                            "summary": "Invalid token.",
                            "value": {"detail": "Invalid token."},
                        },
                        "User does not exist": {
                            "summary": "User does not exist.",
                            "value": {"detail": "User does not exist."},
                        },
                    }
                }
            },
        },
        403: {
            "description": "Forbidden - User does not have enough permissions.",
            "content": {
                "application/json": {"example": {"detail": "Not enough permissions"}}
            },
        },
        404: {
            "description": "Cart item with the given movie ID was not found.",
            "content": {
                "application/json": {
                    "example": {
                        "detail": "Cart item with the given movie ID was not found."
                    }
                }
            },
        },
    },
    status_code=status.HTTP_204_NO_CONTENT,
)
async def delete_cart_item(
    movie_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: UserModel = AnyAuthenticatedUser,
) -> None:
    """
    Delete a cart item from user's cart by movie ID.

    Only authenticated users can perform this action.

    Args:
        movie_id (int): The unique identifier of the movie to delete cart item.
        current_user (UserModel): Authenticated user with required permissions.
        db (AsyncSession): The asynchronous database session.

    Raises:
        HTTPException:
            - 401 Unauthorized if token has expired or invalid or user does not exist.
            - 403 Forbidden - User does not have enough permissions.
            - 404 Not found if the movie is not in user's cart.
    """
    stmt = (
        select(CartItemModel)
        .join(CartModel)
        .where(CartModel.user_id == current_user.id, CartItemModel.movie_id == movie_id)
    )
    result = await db.execute(stmt)
    cart_item = result.scalar_one_or_none()

    if cart_item is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Cart item with the given movie ID was not found.",
        )

    await db.delete(cart_item)
    await db.commit()


@router.delete(
    "/items/",
    summary="Remove all cart item from the user's cart",
    description="Remove all cart item the from user's cart",
    responses={
        401: {
            "description": "Unauthorized - Token has expired or Invalid token or User does not exist",
            "content": {
                "application/json": {
                    "examples": {
                        "token has expired": {
                            "summary": "Token has expired.",
                            "value": {"detail": "Token has expired"},
                        },
                        "Invalid token": {
                            "summary": "Invalid token.",
                            "value": {"detail": "Invalid token."},
                        },
                        "User does not exist": {
                            "summary": "User does not exist.",
                            "value": {"detail": "User does not exist."},
                        },
                    }
                }
            },
        },
        403: {
            "description": "Forbidden - User does not have enough permissions.",
            "content": {
                "application/json": {"example": {"detail": "Not enough permissions"}}
            },
        },
        404: {
            "description": "The cart is empty.",
            "content": {
                "application/json": {"example": {"detail": "The cart is empty."}}
            },
        },
    },
    status_code=status.HTTP_204_NO_CONTENT,
)
async def delete_all_cart_items(
    current_user: UserModel = AnyAuthenticatedUser,
    db: AsyncSession = Depends(get_db),
) -> None:
    """
    Delete all cart items from user's cart.

    Only authenticated users can perform this action.

    Args:
        current_user (UserModel): Authenticated user with required permissions.
        db (AsyncSession): The asynchronous database session.

    Raises:
        HTTPException:
            - 401 Unauthorized if token has expired or invalid or user does not exist.
            - 403 Forbidden - User does not have enough permissions.
            - 404 Not found if the user's cart is empty.
    """
    stmt = (
        select(CartItemModel)
        .join(CartModel)
        .where(CartModel.user_id == current_user.id)
    )
    result = await db.execute(stmt)
    cart_items = result.scalars().unique().all()

    if not cart_items:
        return

    for cart_item in cart_items:
        await db.delete(cart_item)
    await db.commit()
