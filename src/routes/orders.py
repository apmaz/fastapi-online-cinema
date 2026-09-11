from datetime import datetime, timedelta, date, time
from decimal import Decimal

from fastapi import APIRouter, Depends, BackgroundTasks, HTTPException, Query
from fastapi.security import HTTPBearer
from sqlalchemy import select, func
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload, selectinload
from starlette import status

from src.config import get_accounts_email_notificator
from src.notifications import EmailSenderInterface
from src.security.permissions import AnyAuthenticatedUser, AdminOnly
from src.database import get_postgresql_db as get_db
from src.models import (
    CartItemModel,
    CartModel,
    UserModel,
    MovieModel,
    OrderModel,
    OrderItemModel,
    StatusOrderEnum,
)

from src.schemas import (
    OrderItemBaseSchema,
    OrderCreateSchema,
    OrderListSchema,
    OrderDetailSchema,
    OrderBaseSchema,
)

router = APIRouter()
oauth2_scheme = HTTPBearer()


@router.post(
    "/",
    response_model=OrderCreateSchema,
    summary="Create a new order",
    description="Create a new order with movies",
    responses={
        400: {
            "description": "Bad Request - No available movies found",
            "content": {
                "application/json": {"example": {"detail": "No available movies found"}}
            },
        },
        401: {
            "description": "Unauthorized - Token issues or user not found",
            "content": {
                "application/json": {
                    "examples": {
                        "token_expired": {
                            "summary": "Token has expired",
                            "value": {"detail": "Token has expired"},
                        },
                        "invalid_token": {
                            "summary": "Invalid token",
                            "value": {"detail": "Invalid token"},
                        },
                        "user_not_found": {
                            "summary": "User does not exist",
                            "value": {"detail": "User does not exist"},
                        },
                    }
                }
            },
        },
        404: {
            "description": "Not Found - No cart movies found.",
            "content": {
                "application/json": {"example": {"detail": "No cart movies found."}}
            },
        },
        500: {
            "description": "Internal Server Error - An error occurred during order creating.",
            "content": {
                "application/json": {
                    "example": {"detail": "An error occurred during order creating."}
                }
            },
        },
    },
)
async def create_order(
    background_tasks: BackgroundTasks,
    current_user: UserModel = AnyAuthenticatedUser,
    email_sender: EmailSenderInterface = Depends(get_accounts_email_notificator),
    db: AsyncSession = Depends(get_db),
) -> OrderCreateSchema:
    """
    Create a new order.

    Only authenticated users can perform this action.

    This endpoint checks whether the current user's cart contains movies
    that are already included in other paid or pending orders, or movies
    that no longer exist in the database. If such movies are found,
    the user will be notified via email.

     Args:
        current_user (UserModel): Authenticated user with required permissions.
        db (AsyncSession): The asynchronous database session.
        background_tasks: (BackgroundTasks) The background tasks to run.
        email_sender (EmailSenderInterface): The asynchronous email sender.

    Returns:
        OrderCreateSchema: The details of the order.

    Raises:
        Raises:
         HTTPException:
         - 400 Bad Request - No available movies found
         - 401 Unauthorized - Token has expired or invalid or user does not exist.
         - 403 Forbidden - User does not have enough permissions.
         - 404 Not Found - No cart movies found.
         - 500 Internal Server Error - An error occurred during order creating.
    """
    stmt = (
        select(CartItemModel)
        .join(CartItemModel.cart)
        .where(CartModel.user_id == current_user.id)
    )
    result = await db.execute(stmt)
    cart_movies = result.scalars().all()

    if not cart_movies:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="No cart movies found"
        )

    cart_movies_ids = [movie.movie_id for movie in cart_movies]

    stmt = (
        select(OrderItemModel)
        .join(OrderItemModel.order)
        .where(
            OrderModel.user_id == current_user.id,
            OrderModel.status == StatusOrderEnum.PAID,
            OrderItemModel.movie_id.in_(cart_movies_ids),
        )
    )
    result = await db.execute(stmt)
    paid_movies = result.scalars().all()

    paid_movies_ids = [movie.movie_id for movie in paid_movies]

    stmt = (
        select(OrderItemModel)
        .join(OrderItemModel.order)
        .where(
            OrderModel.user_id == current_user.id,
            OrderModel.status == StatusOrderEnum.PENDING,
            OrderItemModel.movie_id.in_(cart_movies_ids),
        )
    )
    result = await db.execute(stmt)
    pending_movies = result.scalars().all()

    pending_movies_ids = [movie.movie_id for movie in pending_movies]

    stmt = (
        select(CartItemModel)
        .join(CartItemModel.cart)
        .outerjoin(CartItemModel.movie)
        .where(CartModel.user_id == current_user.id, MovieModel.id.is_(None))
    )
    result = await db.execute(stmt)
    not_exist_movies = result.scalars().all()

    not_exist_movies_ids = [movie.movie_id for movie in not_exist_movies]

    available_movies = [
        item.movie_id
        for item in cart_movies
        if item.movie_id not in not_exist_movies_ids
        and item.movie_id not in pending_movies_ids
        and item.movie_id not in paid_movies_ids
    ]

    unavailable_movies = [
        item.movie_id
        for item in cart_movies
        if item.movie_id in not_exist_movies_ids
        or item.movie_id in paid_movies_ids
        or item.movie_id in pending_movies_ids
    ]

    unavailable_movies_dict = {
        "not_exist_movies_IDs": not_exist_movies_ids,
        "paid_movies_IDs": paid_movies_ids,
        "pending_movies_IDs": pending_movies_ids,
    }

    if not available_movies:
        if unavailable_movies:
            await email_sender.notify_item_remove_from_order(
                email=current_user.email,
                movies_id=unavailable_movies_dict
            )
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "message": "No available movies found",
                "not_exist_movies_IDs": unavailable_movies_dict.get(
                    "not_exist_movies_IDs"
                ),
                "paid_movies_IDs": unavailable_movies_dict.get("paid_movies_IDs"),
                "pending_movies_IDs": unavailable_movies_dict.get("pending_movies_IDs"),
            },
        )
    else:
        stmt_order_amount = select(func.sum(MovieModel.price)).where(
            MovieModel.id.in_(available_movies)
        )
        result = await db.execute(stmt_order_amount)
        total_order_amount = Decimal(result.scalar_one_or_none() or 0)

        stmt = select(MovieModel).where(MovieModel.id.in_(available_movies))
        result = await db.execute(stmt)
        order_movies = result.scalars().all()

        try:
            order = OrderModel(user_id=current_user.id, total_amount=total_order_amount)
            db.add(order)
            await db.flush()

            for movie in order_movies:
                db.add(
                    OrderItemModel(
                        order_id=order.id, movie_id=movie.id, price_at_order=movie.price
                    )
                )

            await db.commit()
        except SQLAlchemyError as e:
            await db.rollback()
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="An error occurred during order creating.",
            ) from e

        stmt = select(OrderItemModel).where(OrderItemModel.order_id == order.id)
        result = await db.execute(stmt)
        order_movies = result.scalars().all()

        order_items = [
            OrderItemBaseSchema.model_validate(item) for item in order_movies
        ]

        if unavailable_movies:
            background_tasks.add_task(
                email_sender.notify_item_remove_from_order,
                email=current_user.email,
                movies_id=unavailable_movies_dict,
            )

        return OrderCreateSchema(
            order_id=order.id,
            user_id=current_user.id,
            status=order.status,
            created_at=order.created_at,
            total_amount=order.total_amount,
            order_items=order_items,
        )


@router.get(
    "/",
    response_model=OrderListSchema,
    summary="Get all orders",
    description="Get all orders for the current user with the ability "
    "to search by movie name, creation date, and payment status.",
    responses={
        401: {
            "description": "Unauthorized - Token issues or user not found",
            "content": {
                "application/json": {
                    "examples": {
                        "token_expired": {
                            "summary": "Token has expired",
                            "value": {"detail": "Token has expired"},
                        },
                        "invalid_token": {
                            "summary": "Invalid token",
                            "value": {"detail": "Invalid token"},
                        },
                        "user_not_found": {
                            "summary": "User does not exist",
                            "value": {"detail": "User does not exist"},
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
    },
)
async def get_order_list(
    movie_name: str | None = Query(default=None, description="Search by movie name."),
    created_at: date | None = Query(
        default=None, description="Search by created at date (ex. '2027-07-17')."
    ),
    payment_status: StatusOrderEnum | None = Query(
        default=None, description="Search by payment status."
    ),
    db: AsyncSession = Depends(get_db),
    current_user: UserModel = AnyAuthenticatedUser,
) -> OrderListSchema:
    """
    This function retrieves a list of orders with their movie items and supports
    searching by movie name, creation date, and payment status.

    Only authenticated users can perform this action.

    Args:
        movie_name (str) The name of the movie.
        created_at (date) The creation date of the order.
        payment_status (StatusOrderEnum) The payment status.
        current_user (UserModel): Authenticated user with required permissions.
        db (AsyncSession): The asynchronous database session.

    Returns:
        OrderListSchema: Response containing the list of orders along with their movie items.

    Raises:
        HTTPException:
            - 401 Unauthorized if token has expired or invalid or user does not exist.
            - 403 Forbidden - User does not have enough permissions.
    """
    filter_condition = []

    if created_at:
        start_date = datetime.combine(created_at, time.min)
        end_date = start_date + timedelta(days=1)

        filter_condition.extend(
            [
                OrderModel.created_at >= start_date,
                OrderModel.created_at < end_date,
            ]
        )

    if payment_status:
        filter_condition.append(OrderModel.status == payment_status)

    if movie_name:
        filter_condition.append(MovieModel.name.ilike(f"%{movie_name}%"))

    stmt = (
        select(OrderModel)
        .where(OrderModel.user_id == current_user.id)
        .options(joinedload(OrderModel.order_items).selectinload(OrderItemModel.movie))
        .join(OrderItemModel)
        .join(MovieModel)
    )
    if filter_condition:
        stmt = stmt.where(*filter_condition)

    result = await db.execute(stmt)
    orders = result.scalars().unique().all()

    response = [OrderDetailSchema.model_validate(order) for order in orders]

    return OrderListSchema(orders=response)


@router.get(
    "/admin/",
    response_model=OrderListSchema,
    summary="Get all user's orders",
    description="Get all user's orders for admin or moderator with the ability "
    "to search by user ID, creation date, and payment status.",
    responses={
        401: {
            "description": "Unauthorized - Token issues or user not found",
            "content": {
                "application/json": {
                    "examples": {
                        "token_expired": {
                            "summary": "Token has expired",
                            "value": {"detail": "Token has expired"},
                        },
                        "invalid_token": {
                            "summary": "Invalid token",
                            "value": {"detail": "Invalid token"},
                        },
                        "user_not_found": {
                            "summary": "User does not exist",
                            "value": {"detail": "User does not exist"},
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
    },
)
async def get_all_orders_list(
    user_id: int | None = Query(default=None, description="Search by user ID."),
    created_at: date | None = Query(
        default=None, description="Search by created at date (ex. '2027-07-17')."
    ),
    payment_status: StatusOrderEnum | None = Query(
        default=None, description="Search by payment status."
    ),
    db: AsyncSession = Depends(get_db),
    current_user: UserModel = AdminOnly,
) -> OrderListSchema:
    """
    This function retrieves a list of all user's orders with their movie items and supports
    searching by user ID, creation date, and payment status.

    Only admin or moderator can perform this action.

    Args:
        user_id (str) The user ID.
        created_at (date) The creation date of the order.
        payment_status (StatusOrderEnum) The payment status.
        current_user (UserModel): Authenticated user with required permissions.
        db (AsyncSession): The asynchronous database session.

    Returns:
        OrderListSchema: Response containing the list of orders along with their movie items.

    Raises:
        HTTPException:
            - 401 Unauthorized if token has expired or invalid or user does not exist.
            - 403 Forbidden - User does not have enough permissions.
    """
    filter_condition = []

    if created_at:
        start_date = datetime.combine(created_at, time.min)
        end_date = start_date + timedelta(days=1)

        filter_condition.extend(
            [
                OrderModel.created_at >= start_date,
                OrderModel.created_at < end_date,
            ]
        )

    if payment_status:
        filter_condition.append(OrderModel.status == payment_status)

    if user_id:
        filter_condition.append(OrderModel.user_id == user_id)

    stmt = select(OrderModel).options(
        joinedload(OrderModel.order_items).selectinload(OrderItemModel.movie)
    )
    if filter_condition:
        stmt = stmt.where(*filter_condition)

    result = await db.execute(stmt)
    orders = result.scalars().unique().all()

    response = [OrderDetailSchema.model_validate(order) for order in orders]

    return OrderListSchema(orders=response)


@router.get(
    "/{order_id}/",
    summary="Retrieve detailed information about an order",
    description="Retrieve detailed information about a specific order by ID.",
    response_model=OrderDetailSchema,
    responses={
        401: {
            "description": "Unauthorized - Token issues or user not found",
            "content": {
                "application/json": {
                    "examples": {
                        "token_expired": {
                            "summary": "Token has expired",
                            "value": {"detail": "Token has expired"},
                        },
                        "invalid_token": {
                            "summary": "Invalid token",
                            "value": {"detail": "Invalid token"},
                        },
                        "user_not_found": {
                            "summary": "User does not exist",
                            "value": {"detail": "User does not exist"},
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
            "description": "Not Found - Order not found.",
            "content": {
                "application/json": {"example": {"detail": "Order not found."}}
            },
        },
    },
)
async def get_order_by_id(
    order_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: UserModel = AnyAuthenticatedUser,
) -> OrderDetailSchema:
    """
    This function retrieves detail information about order by its ID.
    Only authenticated users can perform this action.

    Args:
        order_id (int) The unique identifier of the order to retrieve.
        current_user (UserModel): Authenticated user with required permissions.
        db (AsyncSession): The asynchronous database session.

    Returns:
        OrderDetailSchema: The details of the requested order.

    Raises:
         HTTPException:
            - 401 Unauthorized if token has expired or invalid or user does not exist.
            - 403 Forbidden - User does not have enough permissions.
            - 404 Not found error if the order with the given ID is not found.
    """
    stmt = (
        select(OrderModel)
        .where(
            OrderModel.user_id == current_user.id,
            OrderModel.id == order_id,
        )
        .options(
            selectinload(OrderModel.order_items).selectinload(OrderItemModel.movie)
        )
    )
    result = await db.execute(stmt)
    order = result.scalar_one_or_none()

    if order is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Order not found.")

    return OrderDetailSchema.model_validate(order)


@router.patch(
    "/{order_id}/cancel/",
    summary="Cancel an order",
    description="Cancel an order by ID.",
    response_model=OrderBaseSchema,
    responses={
        400: {
            "description": "Bad Request - The order cannot be canceled.",
            "content": {
                "application/json": {
                    "examples": {
                        "status is paid": {
                            "summary": "Order cannot be canceled because it is already paid.",
                            "value": {
                                "detail": "Order cannot be canceled because it is already paid."
                            },
                        },
                        "status is canceled": {
                            "summary": "Order cannot be canceled because it is already canceled.",
                            "value": {
                                "detail": "Order cannot be canceled because it is already canceled."
                            },
                        },
                    }
                }
            },
        },
        401: {
            "description": "Unauthorized - Token issues or user not found",
            "content": {
                "application/json": {
                    "examples": {
                        "token_expired": {
                            "summary": "Token has expired",
                            "value": {"detail": "Token has expired"},
                        },
                        "invalid_token": {
                            "summary": "Invalid token",
                            "value": {"detail": "Invalid token"},
                        },
                        "user_not_found": {
                            "summary": "User does not exist",
                            "value": {"detail": "User does not exist"},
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
            "description": "Not Found - Order not found.",
            "content": {
                "application/json": {"example": {"detail": "Order not found."}}
            },
        },
        500: {
            "description": "Internal Server Error - An error occurred during cancel order.",
            "content": {
                "application/json": {
                    "example": {"detail": "An error occurred during cancel order."}
                }
            },
        },
    },
)
async def cancel_order_by_id(
    order_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: UserModel = AnyAuthenticatedUser,
) -> OrderBaseSchema:
    """
    This function cancels an order by ID.
    Only authenticated users can perform this action.

    Args:
        order_id (int) The unique identifier of the order to cancel.
        current_user (UserModel): Authenticated user with required permissions.
        db (AsyncSession): The asynchronous database session.

    Returns:
        OrderBaseSchema: The information about order.

    Raises:
         HTTPException:
            - 400 Bad Request - The order cannot be canceled.
            - 401 Unauthorized if token has expired or invalid or user does not exist.
            - 403 Forbidden - User does not have enough permissions.
            - 404 Not found error if the order with the given ID is not found.
            - 500 Internal Server Error - An error occurred during cancel order.

    """
    stmt = select(OrderModel).where(
        OrderModel.id == order_id, OrderModel.user_id == current_user.id
    )
    result = await db.execute(stmt)
    order = result.scalar_one_or_none()

    if order is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Order not found.")

    if order.status == StatusOrderEnum.PAID:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            detail="Order cannot be canceled because it is already paid.",
        )

    if order.status == StatusOrderEnum.CANCELED:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            detail="Order cannot be canceled because it is already canceled.",
        )

    if order.status == StatusOrderEnum.REFUNDED:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            detail="Order cannot be canceled because it was refunded.",
        )

    try:
        order.status = StatusOrderEnum.CANCELED
        await db.commit()
        await db.refresh(order)
    except SQLAlchemyError as e:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An error occurred during cancel order.",
        ) from e

    return OrderBaseSchema.model_validate(order)
