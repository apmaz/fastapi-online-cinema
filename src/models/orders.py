import enum
from datetime import datetime
from decimal import Decimal
from typing import List

from sqlalchemy import Integer, ForeignKey, DateTime, func, Enum, Numeric
from sqlalchemy.orm import Mapped, relationship, mapped_column

from src.models import Base
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from src.models import MovieModel, UserModel, PaymentModel, PaymentItemModel


class StatusOrderEnum(str, enum.Enum):
    PENDING = "pending"
    PAID = "paid"
    CANCELED = "canceled"
    REFUNDED = "refunded"


class OrderModel(Base):
    __tablename__ = "orders"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id"), nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    status: Mapped[StatusOrderEnum] = mapped_column(
        Enum(StatusOrderEnum), nullable=False, default=StatusOrderEnum.PENDING
    )
    total_amount: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)

    order_items: Mapped[List["OrderItemModel"]] = relationship(
        back_populates="order", cascade="all, delete-orphan"
    )

    user: Mapped["UserModel"] = relationship(back_populates="orders", uselist=False)
    payments: Mapped[List["PaymentModel"]] = relationship(back_populates="order")

    def __repr__(self):
        return (
            f"<OrderModel("
            f"id: {self.id}, "
            f"created_at: {self.created_at}, "
            f"status: {self.status}, "
            f"total_amount: {self.total_amount}, "
            f"user_id: {self.user_id})>"
        )


class OrderItemModel(Base):
    __tablename__ = "order_items"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    order_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("orders.id", ondelete="CASCADE"), nullable=False
    )
    movie_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("movies.id"), nullable=False
    )
    price_at_order: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)

    order: Mapped["OrderModel"] = relationship(back_populates="order_items")
    movie: Mapped["MovieModel"] = relationship(back_populates="order_items")
    payment_items: Mapped[List["PaymentItemModel"]] = relationship(
        back_populates="order_item"
    )

    def __repr__(self):
        return (
            f"<OrderItemModel("
            f"id: {self.id}, "
            f"order_id: {self.order_id}, "
            f"movie_id: {self.movie_id},"
            f"price_at_order: {self.price_at_order})>"
        )
