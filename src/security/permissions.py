from fastapi import Depends

from src.models import UserGroupEnum
from src.celery.dependency_celery import require_role

AnyAuthenticatedUser = Depends(
    require_role(UserGroupEnum.USER, UserGroupEnum.MODERATOR, UserGroupEnum.ADMIN)
)

ModeratorOrAdmin = Depends(require_role(UserGroupEnum.MODERATOR, UserGroupEnum.ADMIN))

AdminOnly = Depends(require_role(UserGroupEnum.ADMIN))
