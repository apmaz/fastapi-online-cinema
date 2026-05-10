from datetime import datetime
from typing import TYPE_CHECKING, List

from sqlalchemy import Integer, ForeignKey, DateTime, func, UniqueConstraint
from sqlalchemy.orm import Mapped, relationship, mapped_column

from src.models.base import Base
from src.models.movies import MovieModel

if TYPE_CHECKING:
    from src.models.accounts import UserModel


class CartModel(Base):
    __tablename__ = "carts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id"), unique=True, nullable=False
    )

    user: Mapped["UserModel"] = relationship(back_populates="cart")
    cart_items: Mapped[List["CartItemModel"]] = relationship(back_populates="cart")

    def __repr__(self):
        return f"<CartModel(id: {self.id}, user {self.user_id})>"


class CartItemModel(Base):
    __tablename__ = "cart_items"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    cart_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("carts.id"), nullable=False
    )
    movie_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("movies.id"), nullable=False
    )
    added_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    cart: Mapped[CartModel] = relationship(back_populates="cart_items")
    movie: Mapped[MovieModel] = relationship(back_populates="cart_items")

    __table_args__ = (
        UniqueConstraint(
            "cart_id",
            "movie_id",
            name="unique_cart_movie",
        ),
    )

    def __repr__(self):
        return (
            f"<CartItemModel("
            f"id: {self.id}, "
            f"cart_id: {self.cart_id}, "
            f"movie_id: {self.movie_id})>"
        )
