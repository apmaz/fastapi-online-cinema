from datetime import date, datetime, time, timedelta
from venv import logger

import stripe
from fastapi import APIRouter, HTTPException, Depends, BackgroundTasks, Query
from psycopg2._psycopg import Decimal
from sqlalchemy import select, delete
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload
from starlette import status
from starlette.requests import Request
from starlette.responses import JSONResponse
from fastapi.templating import Jinja2Templates

from src.schemas import (
    PaymentDetailSchema,
    PaymentListSchema,
    CreateCheckoutSessionResponseSchema,
    RefundDetailSchema,
)
from src.notifications import EmailSenderInterface
from src.models import (
    UserModel,
    OrderModel,
    StatusOrderEnum,
    OrderItemModel,
    CartItemModel,
    RefundModel,
    StatusPaymentEnum,
    PaymentModel,
    PaymentItemModel,
    StatusRefundEnum
)
from src.security.permissions import AnyAuthenticatedUser, ModeratorOrAdmin, AdminOnly
from src.database import get_sqlite_db as get_db
from src.config.dependencies import get_settings, get_accounts_email_notificator

settings = get_settings()

router = APIRouter()
stripe.api_key = settings.STRIPE_SECRET_KEY
stripe_templates = Jinja2Templates(directory="src/notifications/templates/stripe/")


@router.post(
    "/{order_id}/checkout_session/",
    response_model=CreateCheckoutSessionResponseSchema,
    summary="Create checkout session for payment",
    description="Create a new Strip session for payment the order",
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
        404: {
            "description": "Not Found - Order not found.",
            "content": {
                "application/json": {"example": {"detail": "Order not found."}}
            },
        },
    },
)
async def create_checkout_session(
    order_id: int,
    current_user: UserModel = AnyAuthenticatedUser,
    db: AsyncSession = Depends(get_db),
) -> CreateCheckoutSessionResponseSchema:
    """
    - Verify that the order total amount matches the payment amount
    before creating a Stripe Checkout session.
    - Create a Stripe Checkout session for payment of an order.

    Only authenticated users can perform this action.

    Args:
        order_id (int): The order ID.
        current_user (UserModel): The authenticated user.
        db (AsyncSession): The asynchronous database session.

    Returns:
        CreateCheckoutSessionResponseSchema: Response containing the Stripe Checkout URL.

    Raises:
        HTTPException:
            - 401 Unauthorized: Authentication token is invalid or expired, or the user does not exist.
            - 404 Not Found: An order with the specified ID was not found.
    """
    stmt = (
        select(OrderModel)
        .options(
            selectinload(OrderModel.order_items).selectinload(OrderItemModel.movie)
        )
        .where(
            OrderModel.user_id == current_user.id,
            OrderModel.id == order_id,
            OrderModel.status == StatusOrderEnum.PENDING,
        )
    )
    result = await db.execute(stmt)
    order = result.scalar_one_or_none()

    if order is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Order not found.")

    check_order_sum = sum(item.movie.price for item in order.order_items)

    if order.total_amount != check_order_sum:
        old_order_total_amount = order.total_amount
        order.total_amount = check_order_sum

        logger.info(
            f"Sum of order with id: {order.id} changed from "
            f"{old_order_total_amount} to {check_order_sum}"
        )

        db.add(order)
        await db.commit()

    try:
        session = await stripe.checkout.Session.create_async(
            line_items=[
                {
                    "price_data": {
                        "currency": "usd",
                        "product_data": {"name": item.movie.name},
                        "unit_amount": int(item.movie.price * 100),
                    },
                    "quantity": 1,
                }
                for item in order.order_items
            ],
            metadata={
                "user_id": current_user.id,
                "email": current_user.email,
                "order_id": order_id,
                "order_total_amount": order.total_amount,
            },
            payment_intent_data={
                "metadata": {
                    "user_id": current_user.id,
                    "email": current_user.email,
                    "order_id": order_id,
                    "order_total_amount": order.total_amount,
                }
            },
            mode="payment",
            success_url=settings.BASE_URL
            + settings.API_VERSION_PREFIX
            + "/payments/success?session_id={CHECKOUT_SESSION_ID}",
            cancel_url=settings.BASE_URL
            + settings.API_VERSION_PREFIX
            + "/payments/cancel",
            customer_email=current_user.email,
        )

        return CreateCheckoutSessionResponseSchema(checkout_url=session.url)

    except Exception as e:
        raise HTTPException(status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))


@router.post(
    "/webhook/stripe/",
    summary="Receive Stripe webhook events",
    description="Endpoint for receiving and processing Stripe webhook events.",
    responses={
        200: {
            "description": "Webhook processed successfully.",
            "content": {
                "application/json": {
                    "example": {"detail": "Webhook processed successfully"}
                }
            },
        },
        400: {
            "description": "Invalid signature.",
            "content": {
                "application/json": {"example": {"detail": "Invalid signature."}}
            },
        },
    },
)
async def stripe_webhook(
    request: Request,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
    email_sender: EmailSenderInterface = Depends(get_accounts_email_notificator),
):
    """
    Receive and process Stripe webhook events.

    - Handles successful payments, failed payments, and expired sessions,
    and logs everything except successful payments.
    - Sends email notifications for all payment outcomes.
    - Does automatic refund if payment amount mismatch with order total amount.
    - Logs if failed payment or expired sessions.
    """
    payload = await request.body()
    sig_header = request.headers.get("stripe-signature")
    webhook_secret = settings.STRIPE_WEBHOOK_SECRET

    try:
        event = stripe.Webhook.construct_event(payload, sig_header, webhook_secret)
    except stripe.error.SignatureVerificationError:
        return JSONResponse(
            status_code=status.HTTP_400_BAD_REQUEST,
            content={"error": "Invalid signature"},
        )

    if event["type"] == "checkout.session.completed":
        session = event["data"]["object"]

        if session["payment_status"] == "paid":
            stmt = select(PaymentModel).where(
                PaymentModel.external_payment_id == session["payment_intent"]
            )
            result = await db.execute(stmt)
            existing_payment = result.scalar_one_or_none()

            if existing_payment is not None:
                return {"status": "Payment already processed"}

            stmt = (
                select(OrderModel)
                .options(selectinload(OrderModel.order_items))
                .where(OrderModel.id == session["metadata"]["order_id"])
            )
            result = await db.execute(stmt)
            order = result.scalar_one_or_none()

            if order is None:
                logger.error(
                    f"Order with ID: {session['metadata']['order_id']} not found"
                )

                return {"status": "Order not found"}

            if order.total_amount * 100 != session["amount_total"]:
                logger.error(
                    f"Stripe rejected: "
                    f"user_id={session["metadata"]["user_id"]}, "
                    f"order_id={session["metadata"]["order_id"]}, "
                    f"payment_intent={session["payment_intent"]}, "
                    f"order_total_amount={order.total_amount}, "
                    f"payment_total_amount={session["amount_total"] / 100}, "
                    f"reason=reason: 'Payment amount and order total amount mismatch'."
                )

                payment = PaymentModel(
                    user_id=session["metadata"]["user_id"],
                    order_id=session["metadata"]["order_id"],
                    status=StatusPaymentEnum.SUCCESSFUL,
                    amount=session["amount_total"] / 100,
                    external_payment_id=session["payment_intent"],
                )

                db.add(payment)
                await db.flush()

                for item in order.order_items:
                    payment_item = PaymentItemModel(
                        payment_id=payment.id,
                        order_item_id=item.id,
                        price_at_payment=item.price_at_order,
                    )
                    db.add(payment_item)

                await db.commit()

                refund = await stripe.Refund.create_async(
                    payment_intent=session["payment_intent"]
                )

                refund_payment = RefundModel(
                    payment_id=payment.id,
                    payment_intent=refund["payment_intent"],
                    refund_amount=refund["amount"] / 100,
                    currency=refund["currency"],
                    status=refund["status"],
                )
                db.add(refund_payment)
                await db.flush()

                order.status = StatusOrderEnum.CANCELED
                payment.status = StatusPaymentEnum.REFUNDED

                stmt = delete(CartItemModel).where(
                    CartItemModel.cart.has(user_id=session["metadata"]["user_id"])
                )
                await db.execute(stmt)

                await db.commit()
                background_tasks.add_task(
                    email_sender.notify_order_payment_mismatch_refund,
                    order_id=payment.order_id,
                    refund_amount=refund_payment.refund_amount,
                    order_amount=order.total_amount,
                    currency=refund_payment.currency,
                    email=session["metadata"]["email"],
                )

                return {
                    "status": "Payment has been refunded because of "
                    "an order amount mismatch with the payment amount"
                }
            else:
                payment = PaymentModel(
                    user_id=session["metadata"]["user_id"],
                    order_id=session["metadata"]["order_id"],
                    status=StatusPaymentEnum.SUCCESSFUL,
                    amount=session["amount_total"] / 100,
                    external_payment_id=session["payment_intent"],
                )

                db.add(payment)
                await db.flush()

                for item in order.order_items:
                    payment_item = PaymentItemModel(
                        payment_id=payment.id,
                        order_item_id=item.id,
                        price_at_payment=item.price_at_order,
                    )
                    db.add(payment_item)

                order.status = StatusOrderEnum.PAID

                stmt = delete(CartItemModel).where(
                    CartItemModel.cart.has(user_id=session["metadata"]["user_id"])
                )
                await db.execute(stmt)

                await db.commit()
                background_tasks.add_task(
                    email_sender.notify_order_payment_success,
                    order_id=payment.order_id,
                    payment_amount=session["amount_total"] / 100,
                    currency=session["currency"],
                    email=session["metadata"]["email"],
                )

                return {"status": "Payment was successful"}

    elif event["type"] == "checkout.session.expired":
        session = event["data"]["object"]

        stmt = (
            select(OrderModel)
            .options(selectinload(OrderModel.order_items))
            .where(OrderModel.id == session["metadata"]["order_id"])
        )
        result = await db.execute(stmt)
        order = result.scalar_one_or_none()
        if order is None:
            logger.error(f"Order with ID: {session["metadata"]["order_id"]} not found")

            return {"status": "Order not found"}

        payment = PaymentModel(
            user_id=session["metadata"]["user_id"],
            order_id=session["metadata"]["order_id"],
            status=StatusPaymentEnum.CANCELED,
            amount=session["amount_total"] / 100,
            external_payment_id=session["payment_intent"],
        )
        db.add(payment)
        await db.flush()

        for item in order.order_items:
            payment_item = PaymentItemModel(
                payment_id=payment.id,
                order_item_id=item.id,
                price_at_payment=item.price_at_order,
            )
            db.add(payment_item)

        stmt = delete(CartItemModel).where(
            CartItemModel.cart.has(user_id=session["metadata"]["user_id"])
        )
        await db.execute(stmt)
        await db.commit()

        background_tasks.add_task(
            email_sender.notify_order_payment_expired,
            order_id=session["metadata"]["order_id"],
            payment_amount=session["amount_total"] / 100,
            currency=session["currency"],
            email=session["metadata"]["email"],
        )

        return {"status": "Payment was expired"}

    elif event["type"] == "payment_intent.payment_failed":
        payment_intent = event["data"]["object"]

        stmt = (
            select(OrderModel)
            .options(selectinload(OrderModel.order_items))
            .where(OrderModel.id == payment_intent["metadata"]["order_id"])
        )
        result = await db.execute(stmt)
        order = result.scalar_one_or_none()

        if order is None:
            logger.error(
                f"Order with ID: {payment_intent['metadata']['order_id']} not found"
            )

            return {"status": "Order not found"}

        last_payment_error = payment_intent["last_payment_error"]["message"]

        logger.error(
            f"Payment failed for order with ID: "
            f"{payment_intent['metadata']['order_id']} "
            f"because of {last_payment_error}"
        )

        stmt = delete(CartItemModel).where(
            CartItemModel.cart.has(user_id=payment_intent["metadata"]["user_id"])
        )
        await db.execute(stmt)

        await db.commit()
        background_tasks.add_task(
            email_sender.notify_order_payment_failed,
            order_id=payment_intent["metadata"]["order_id"],
            order_total_amount=payment_intent["metadata"]["order_total_amount"],
            currency=payment_intent["currency"],
            error_message=last_payment_error,
            email=payment_intent["metadata"]["email"],
        )

        return {"status": "Payment failed"}

    return {"status": "Ignored"}


@router.get(
    "/success/",
    summary="Payment success page",
    description="Displays a success page after a completed Stripe Checkout session.",
)
async def success_page(request: Request, session_id: str | None = None):
    return stripe_templates.TemplateResponse(
        request=request,
        name="success.html",
        context={"session_id": session_id},
    )


@router.get(
    "/cancel/",
    summary="Payment cancel page",
    description="Displays a cancel page after the Stripe Checkout session is canceled.",
)
async def cancel_page(request: Request):
    return stripe_templates.TemplateResponse(request=request, name="cancel.html")


@router.post(
    "/{payment_id}/refund/",
    response_model=RefundDetailSchema,
    summary="Create a refund",
    description="Creates a refund for the specified payment ID.",
    responses={
        400: {
            "description": "Bad request - Payment is already refunded, "
            "canceled, or refund status is not 'succeeded'",
            "content": {
                "application/json": {
                    "examples": {
                        "payment_refunded": {
                            "summary": "Payment is already refunded",
                            "value": {"detail": "Payment is already refunded"},
                        },
                        "payment_was_canceled": {
                            "summary": "Payment was canceled",
                            "value": {
                                "detail": "You cannot refund a canceled payment",
                            },
                        },
                        "refund_status_is_not_equal_succeeded": {
                            "summary": "Refund failed",
                            "value": {"detail": "Refund failed"},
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
            "description": "Not found - Order or payment not found",
            "content": {
                "application/json": {
                    "examples": {
                        "order_not_found": {
                            "summary": "Order not found",
                            "value": {"detail": "Order not found"},
                        },
                        "payment_not_found": {
                            "summary": "Payment not found",
                            "value": {"detail": "Payment not found"},
                        },
                    }
                },
            },
        },
    },
)
async def refund_payment(
    payment_id: int,
    background_tasks: BackgroundTasks,
    current_user: UserModel = AdminOnly,
    db: AsyncSession = Depends(get_db),
    email_sender: EmailSenderInterface = Depends(get_accounts_email_notificator),
) -> RefundDetailSchema:
    """
    This endpoint refunds a payment by payment ID.
    Only admin users are allowed to perform this action.

    Args:
        payment_id (int): The payment ID.
        background_tasks: (BackgroundTasks) The background tasks to run.
        current_user (UserModel): The authenticated user.
        db (AsyncSession): The asynchronous database session.
        email_sender (EmailSenderInterface): The asynchronous email sender.

    Returns:
        RefundDetailSchema: Response containing refund details.

    Raises:
        HTTPException:
            - 400 Bad Request: Payment is already refunded, canceled, or refund status is not 'succeeded'"
            - 401 Unauthorized: Authentication token is invalid or expired, or the user does not exist.
            - 403 Forbidden: The user does not have sufficient permissions.
            - 404 Not Found: Order or payment not found.
    """

    stmt = (
        select(PaymentModel)
        .where(
            PaymentModel.id == payment_id,
        )
        .options(selectinload(PaymentModel.order))
    )

    result = await db.execute(stmt)
    payment = result.scalar_one_or_none()

    if payment is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Payment not found")

    if payment.status == StatusPaymentEnum.REFUNDED:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST, detail="Payment is already refunded"
        )

    if payment.status == StatusPaymentEnum.CANCELED:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            detail="You cannot refund a canceled payment",
        )

    if payment.order is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Order not found")

    try:
        refund = await stripe.Refund.create_async(
            payment_intent=payment.external_payment_id
        )
    except stripe.error.StripeError as e:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail=str(e))

    if refund["status"] != StatusRefundEnum.SUCCEEDED:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail="Refund failed")

    refund_payment = RefundModel(
        payment_id=payment.id,
        payment_intent=refund["payment_intent"],
        refund_amount=refund["amount"],
        currency=refund["currency"],
        status=refund["status"],
    )
    db.add(refund_payment)
    await db.flush()

    payment.status = StatusPaymentEnum.REFUNDED
    payment.order.status = StatusOrderEnum.REFUNDED

    await db.commit()
    background_tasks.add_task(
        email_sender.notify_order_payment_refund,
        order_id=payment.order_id,
        refund_amount=refund["amount"],
        currency=refund["currency"],
        email=current_user.email,
    )

    return RefundDetailSchema.model_validate(refund_payment)


@router.get(
    "/admin/",
    response_model=PaymentListSchema,
    summary="Get all user's payments",
    description="Retrieves a list of all payments with optional filtering "
    "by user_id, created_at, and payment_status.",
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
async def get_all_payments_list(
    user_id: str | None = Query(default=None, description="Search by user id."),
    created_at: date | None = Query(
        default=None, description="Search by created at date (ex. '2027-07-17')."
    ),
    payment_status: StatusPaymentEnum | None = Query(
        default=None, description="Search by payment status."
    ),
    db: AsyncSession = Depends(get_db),
    current_user: UserModel = AdminOnly,
) -> PaymentListSchema:
    """
    Retrieves a list of all payments with optional filtering by user ID,
    creation date, and payment status.

    Only admins and moderators can perform this action.

    Args:
        user_id (str | None): Filter payments by user ID.
        created_at (date | None): Filter payments by creation date.
        payment_status (StatusPaymentEnum | None): Filter payments by status.
        db (AsyncSession): The asynchronous database session.
        current_user (UserModel): Authenticated user with the required permissions.

    Returns:
        PaymentListSchema: Response containing a list of payments.

    Raises:
        HTTPException:
        - 401 Unauthorized: Token has expired, is invalid, or the user does not exist.
        - 403 Forbidden: The user does not have sufficient permissions.
    """
    filter_condition = []

    if user_id:
        filter_condition.append(PaymentModel.user_id == user_id)

    if created_at:
        start_date = datetime.combine(created_at, time.min)
        end_date = start_date + timedelta(days=1)

        filter_condition.extend(
            [
                PaymentModel.created_at >= start_date,
                PaymentModel.created_at < end_date,
            ]
        )

    if payment_status:
        filter_condition.append(PaymentModel.status == payment_status)

    stmt = select(PaymentModel)

    if filter_condition:
        stmt = stmt.where(*filter_condition)

    result = await db.execute(stmt)
    payments = result.scalars().unique().all()

    response = [PaymentDetailSchema.model_validate(payment) for payment in payments]

    return PaymentListSchema(payments=response)


@router.get(
    "/",
    response_model=PaymentListSchema,
    summary="Get user payments",
    description="Retrieves a list of payments for the authenticated user.",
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
    },
)
async def get_payments_list(
    db: AsyncSession = Depends(get_db),
    current_user: UserModel = AnyAuthenticatedUser,
) -> PaymentListSchema:
    """
    Retrieves a list of payments for the authenticated user.

    Only authenticated users can perform this action.

    Args:
        db (AsyncSession): The asynchronous database session.
        current_user (UserModel): The authenticated user.

    Returns:
        PaymentListSchema: Response containing a list of payments.

    Raises:
        HTTPException:
            - 401 Unauthorized: Token has expired, is invalid, or the user does not exist.
    """
    stmt = select(PaymentModel).where(PaymentModel.user_id == current_user.id)
    result = await db.execute(stmt)
    payments = result.scalars().unique().all()

    response = [PaymentDetailSchema.model_validate(payment) for payment in payments]

    return PaymentListSchema(payments=response)
