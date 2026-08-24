from fastapi import Depends

from src.config.dependencies import require_role
from src.models import UserGroupEnum

AnyAuthenticatedUser = Depends(
    require_role(UserGroupEnum.USER, UserGroupEnum.MODERATOR, UserGroupEnum.ADMIN)
)

ModeratorOrAdmin = Depends(require_role(UserGroupEnum.MODERATOR, UserGroupEnum.ADMIN))

AdminOnly = Depends(require_role(UserGroupEnum.ADMIN))
