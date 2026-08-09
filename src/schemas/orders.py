from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel

from src.models import StatusOrderEnum
from src.schemas import MovieShortSchema


class OrderItemBaseSchema(BaseModel):
    id: int
    order_id: int
    movie_id: int
    price_at_order: Decimal

    model_config = {"from_attributes": True}


class OrderBaseSchema(BaseModel):
    id: int
    user_id: int
    created_at: datetime
    status: StatusOrderEnum

    model_config = {"from_attributes": True}


class OrderCreateSchema(BaseModel):
    order_id: int
    user_id: int
    created_at: datetime
    status: StatusOrderEnum
    total_amount: Decimal
    order_items: list[OrderItemBaseSchema]

    model_config = {"from_attributes": True}


class OrderListItemSchema(BaseModel):
    id: int
    movie_id: int
    order_id: int
    movie: MovieShortSchema
    price_at_order: Decimal

    model_config = {"from_attributes": True}


class OrderDetailSchema(BaseModel):
    id: int
    user_id: int
    created_at: datetime
    status: StatusOrderEnum
    order_items: list[OrderListItemSchema]

    model_config = {"from_attributes": True}


class OrderListSchema(BaseModel):
    orders: list[OrderDetailSchema]

    model_config = {"from_attributes": True}
