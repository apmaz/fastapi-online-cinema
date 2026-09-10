from src.security.token_manager import JWTAuthManager
from src.config.settings import BaseAppSettings, get_settings
from src.notifications import EmailSenderInterface, EmailSender
from src.storages import S3StorageInterface, S3StorageClient

from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload
from starlette import status

from src.exceptions import BaseSecurityError
from src.models import UserModel, UserGroupEnum
from src.database.session_postgresql import get_postgresql_db as get_db
from src.security.interfaces import JWTAuthManagerInterface

oauth2_scheme = HTTPBearer()


def get_accounts_email_notificator(
    settings: BaseAppSettings = Depends(get_settings),
) -> EmailSenderInterface:
    """
    Retrieve an instance of the EmailSenderInterface configured with the application settings.

    This function creates an EmailSender using the provided settings, which include details such as the email host,
    port, credentials, TLS usage, and the directory and filenames for email templates. This allows the application
    to send various email notifications (e.g., activation, password reset) as required.

    Args:
        settings (BaseAppSettings, optional): The application settings,
        provided via dependency injection from `get_settings`.

    Returns:
        EmailSenderInterface: An instance of EmailSender configured with the appropriate email settings.
    """
    return EmailSender(
        hostname=settings.EMAIL_HOST,
        port=settings.EMAIL_PORT,
        email=settings.EMAIL_HOST_USER,
        password=settings.EMAIL_HOST_PASSWORD,
        use_tls=settings.EMAIL_USE_TLS,
        template_dir=settings.PATH_TO_EMAIL_TEMPLATES_DIR,
        activation_email_template_name=settings.ACTIVATION_EMAIL_TEMPLATE_NAME,
        activation_complete_email_template_name=settings.ACTIVATION_COMPLETE_EMAIL_TEMPLATE_NAME,
        password_email_template_name=settings.PASSWORD_RESET_TEMPLATE_NAME,
        password_complete_email_template_name=settings.PASSWORD_RESET_COMPLETE_TEMPLATE_NAME,
        reply_comment_template_name=settings.REPLY_COMMENT_TEMPLATE_NAME,
        like_comment_template_name=settings.LIKE_COMMENT_TEMPLATE_NAME,
        remove_item_from_order_template_name=settings.REMOVE_ITEM_FROM_ORDER_TEMPLATE_NAME,
        order_payment_mismatch_refund_template_name=settings.ORDER_PAYMENT_MISMATCH_REFUND_TEMPLATE_NAME,
        order_payment_success_template_name=settings.ORDER_PAYMENT_SUCCESS_TEMPLATE_NAME,
        order_payment_failed_template_name=settings.ORDER_PAYMENT_FAILED_TEMPLATE_NAME,
        order_payment_expired_template_name=settings.ORDER_PAYMENT_EXPIRED_TEMPLATE_NAME,
        order_payment_refund_template_name=settings.ORDER_PAYMENT_REFUND_TEMPLATE_NAME,
    )


def get_jwt_auth_manager(
    settings: BaseAppSettings = Depends(get_settings),
) -> JWTAuthManagerInterface:
    """
    Create and return a JWT authentication manager instance.

    This function uses the provided application settings to instantiate a JWTAuthManager, which implements
    the JWTAuthManagerInterface. The manager is configured with secret keys for access and refresh tokens
    as well as the JWT signing algorithm specified in the settings.

    Args:
        settings (BaseAppSettings, optional): The application settings instance.
        Defaults to the output of get_settings().

    Returns:
        JWTAuthManagerInterface: An instance of JWTAuthManager configured with
        the appropriate secret keys and algorithm.
    """
    return JWTAuthManager(
        secret_key_access=settings.SECRET_KEY_ACCESS,
        secret_key_refresh=settings.SECRET_KEY_REFRESH,
        algorithm=settings.JWT_SIGNING_ALGORITHM,
    )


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


def get_s3_storage_client(
    settings: BaseAppSettings = Depends(get_settings),
) -> S3StorageInterface:
    """
    Retrieve an instance of the S3StorageInterface configured with the application settings.

    This function instantiates an S3StorageClient using the provided settings, which include the S3 endpoint URL,
    access credentials, and the bucket name. The returned client can be used to interact with an S3-compatible
    storage service for file uploads and URL generation.

    Args:
        settings (BaseAppSettings, optional): The application settings,
        provided via dependency injection from `get_settings`.

    Returns:
        S3StorageInterface: An instance of S3StorageClient configured with the appropriate S3 storage settings.
    """
    return S3StorageClient(
        endpoint_url=settings.S3_STORAGE_ENDPOINT,
        access_key=settings.S3_STORAGE_ACCESS_KEY,
        secret_key=settings.S3_STORAGE_SECRET_KEY,
        bucket_name=settings.S3_BUCKET_NAME,
    )
