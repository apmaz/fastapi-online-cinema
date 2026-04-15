from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    @classmethod
    def default_order_by(cls, attr: str, order_by: str | None = None):
        if order_by == "asc":
            return [getattr(cls, attr).asc()]
        elif order_by == "desc":
            return [getattr(cls, attr).desc()]
        return None
