from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload
from starlette import status

from src.config import get_jwt_auth_manager
from src.exceptions import BaseSecurityError
from src.models import UserModel, UserGroupEnum
from src.database.session_sqlite import get_sqlite_db as get_db
from src.security.interfaces import JWTAuthManagerInterface

oauth2_scheme = HTTPBearer()


async def get_current_user(
    auth: HTTPAuthorizationCredentials = Depends(oauth2_scheme),
    jwt_manager: JWTAuthManagerInterface = Depends(get_jwt_auth_manager),
    db: AsyncSession = Depends(get_db),
):
    token = auth.credentials

    try:
        decoded_access_token = jwt_manager.decode_access_token(token)
        user_id = decoded_access_token.get("user_id")
    except BaseSecurityError as error:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=str(error),
        )

    stmt = (
        select(UserModel).options(selectinload(UserModel.group)).filter_by(id=user_id)
    )
    result = await db.execute(stmt)
    existing_user = result.scalars().first()

    if not existing_user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User does not exist.",
        )

    return existing_user


def require_role(*required_roles: UserGroupEnum):
    async def role_checker(user: UserModel = Depends(get_current_user)):
        if user.group.name not in required_roles:
            raise HTTPException(
                status.HTTP_403_FORBIDDEN, detail="Not enough permissions"
            )
        return user

    return role_checker
