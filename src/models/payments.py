import enum
from datetime import datetime
from decimal import Decimal
from typing import List

from sqlalchemy import Integer, ForeignKey, DateTime, func, Enum, Numeric, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from src.models import Base
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from src.models import UserModel, OrderModel, OrderItemModel


class StatusPaymentEnum(str, enum.Enum):
    SUCCESSFUL = "successful"
    CANCELED = "canceled"
    REFUNDED = "refunded"


class StatusRefundEnum(enum.Enum):
    PENDING = "pending"
    SUCCEEDED = "succeeded"
    FAILED = "failed"


class PaymentModel(Base):
    __tablename__ = "payments"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("users.id"),
        nullable=False,
    )
    order_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("orders.id"), nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    status: Mapped[StatusPaymentEnum] = mapped_column(
        Enum(StatusPaymentEnum), nullable=False, default=StatusPaymentEnum.SUCCESSFUL
    )
    amount: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    external_payment_id: Mapped[str | None] = mapped_column(
        String(255), unique=True, nullable=True
    )

    user: Mapped["UserModel"] = relationship("UserModel", back_populates="payments")
    order: Mapped["OrderModel"] = relationship("OrderModel", back_populates="payments")

    payment_items: Mapped[List["PaymentItemModel"]] = relationship(
        "PaymentItemModel", back_populates="payment"
    )

    refunds: Mapped[List["RefundModel"]] = relationship(
        "RefundModel", back_populates="payment"
    )

    def __repr__(self):
        return (
            f"<PaymentModel: "
            f"id={self.id}, "
            f"user_id={self.user_id}, "
            f"order_id={self.order_id}, "
            f"created_at={self.created_at}, "
            f"status={self.status}, "
            f"amount={self.amount}, "
            f"external_payment_id={self.external_payment_id}>"
        )


class PaymentItemModel(Base):
    __tablename__ = "payment_items"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    payment_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("payments.id"), nullable=False
    )
    order_item_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("order_items.id"), nullable=False
    )
    price_at_payment: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)

    payment: Mapped["PaymentModel"] = relationship(
        "PaymentModel", back_populates="payment_items"
    )
    order_item: Mapped["OrderItemModel"] = relationship(
        "OrderItemModel", back_populates="payment_items"
    )

    def __repr__(self):
        return (
            f"<PaymentItemModel: "
            f"id={self.id}, "
            f"payment_id={self.payment_id}, "
            f"order_item_id={self.order_item_id}, "
            f"price_at_payment={self.price_at_payment}>"
        )


class RefundModel(Base):
    __tablename__ = "refunds"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    payment_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("payments.id"), nullable=False
    )
    payment_intent: Mapped[str] = mapped_column(String(255), nullable=False)
    refund_amount: Mapped[int] = mapped_column(Integer, nullable=False)
    currency: Mapped[str] = mapped_column(String(10), nullable=False)
    status: Mapped["StatusRefundEnum"] = mapped_column(
        Enum(StatusRefundEnum), nullable=False, default=StatusRefundEnum.PENDING
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    payment: Mapped["PaymentModel"] = relationship(back_populates="refunds")

    def __repr__(self):
        return (
            f"<RefundModel: "
            f"id={self.id}, "
            f"status={self.status}, "
            f"created_at={self.created_at}, "
            f"payment_id={self.payment_id}, "
            f"amount={self.refund_amount}>"
        )
