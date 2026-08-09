import enum


class UserGroupEnum(str, enum.Enum):
    USER = "user"
    MODERATOR = "moderator"
    ADMIN = "admin"


class ReactionEnum(str, enum.Enum):
    LIKE = "like"
    DISLIKE = "dislike"


class GenderEnum(str, enum.Enum):
    MAN = "man"
    WOMAN = "woman"


class StatusOrderEnum(str, enum.Enum):
    PENDING = "pending"
    PAID = "paid"
    CANCELED = "canceled"
    REFUNDED = "refunded"