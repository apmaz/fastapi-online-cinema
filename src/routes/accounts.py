from datetime import timezone, datetime

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy import select, delete
from typing import cast

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload
from starlette import status

from src.security.permissions import AdminOnly
from src.exceptions import BaseSecurityError
from src.config import BaseAppSettings
from src.models import RefreshTokenModel
from src.security.interfaces import JWTAuthManagerInterface
from src.models import (
    UserModel,
    UserGroupModel,
    UserGroupEnum,
    ActivationTokenModel,
    PasswordResetTokenModel,
)
from src.notifications import EmailSenderInterface
from src.schemas import (
    UserRegistrationResponseSchema,
    UserRegistrationRequestSchema,
    MessageResponseSchema,
    ResendActivationLinkResponseSchema,
    UserLoginRequestSchema,
    UserLoginResponseSchema,
    TokenRefreshResponseSchema,
    TokenRefreshRequestSchema,
    ChangePasswordRequestSchema,
    PasswordResetRequestSchema,
    PasswordResetCompleteRequestSchema,
    GroupListResponseSchema,
)

from src.database import get_sqlite_db as get_db
from src.config import (
    get_settings,
    get_jwt_auth_manager,
    get_accounts_email_notificator,
)

settings = get_settings()
router = APIRouter()
oauth2_scheme = HTTPBearer()


@router.post(
    "/register/",
    response_model=UserRegistrationResponseSchema,
    summary="User Registration",
    description="Register a new user with an email and password.",
    status_code=status.HTTP_201_CREATED,
    responses={
        409: {
            "description": "Conflict - User with this email already exists.",
            "content": {
                "application/json": {
                    "example": {
                        "detail": "A user with this email test@example.com already exists."
                    }
                }
            },
        },
        500: {
            "description": "Internal Server Error - An error occurred during user creation.",
            "content": {
                "application/json": {
                    "example": {"detail": "An error occurred during user creation."}
                }
            },
        },
    },
)
async def register_user(
    user_data: UserRegistrationRequestSchema,
    db: AsyncSession = Depends(get_db),
    email_sender: EmailSenderInterface = Depends(get_accounts_email_notificator),
) -> UserRegistrationResponseSchema:
    """
    Endpoint for user registration.

    Registers a new user, hashes their password, and assigns them to the default user group.
    If a user with the same email already exists, an HTTP 409 error is raised.
    In case of any unexpected issues during the creation process, an HTTP 500 error is returned.

    Args:
        user_data (UserRegistrationRequestSchema): The registration details including email and password.
        db (AsyncSession): The asynchronous database session.
        email_sender (EmailSenderInterface): The asynchronous email sender.

    Returns:
        UserRegistrationResponseSchema: The newly created user's details.

    Raises:
        HTTPException:
            - 409 Conflict if a user with the same email exists.
            - 500 Internal Server Error if an error occurs during user creation.
    """
    stmt = select(UserModel).where(UserModel.email == user_data.email)
    result = await db.execute(stmt)
    existing_user = result.scalars().first()
    if existing_user:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"A user with this email {user_data.email} already exists.",
        )

    stmt = select(UserGroupModel).where(UserGroupModel.name == UserGroupEnum.USER)
    result = await db.execute(stmt)
    user_group = result.scalars().first()
    if not user_group:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Default user group not found.",
        )

    try:
        new_user = UserModel.create(
            email=str(user_data.email),
            raw_password=user_data.password,
            group_id=user_group.id,
        )
        db.add(new_user)
        await db.flush()

        activation_token = ActivationTokenModel(user_id=new_user.id)
        db.add(activation_token)

        await db.commit()
        await db.refresh(new_user)
    except SQLAlchemyError as e:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An error occurred during user creation.",
        ) from e
    else:
        activation_link = (
            f"http://127.0.0.1:8000"
            f"{settings.API_VERSION_PREFIX}"
            f"/accounts/activate/?activation_token={activation_token.token}"
        )
        await email_sender.send_activation_email(new_user.email, activation_link)

    return UserRegistrationResponseSchema.model_validate(new_user)


@router.post(
    "/activate/",
    response_model=MessageResponseSchema,
    summary="Activate user account",
    description="Activate a user's account using their activation token.",
    status_code=status.HTTP_200_OK,
    responses={
        400: {
            "description": "Bad Request - The activation token is invalid or expired, "
            "or the user account is already active.",
            "content": {
                "application/json": {
                    "examples": {
                        "invalid_token": {
                            "summary": "Invalid Token",
                            "value": {"detail": "Invalid or expired activation token."},
                        },
                        "already_active": {
                            "summary": "Account Already Active",
                            "value": {"detail": "User account is already active."},
                        },
                    }
                }
            },
        },
    },
)
async def activate_account(
    activation_token: str = Query(...),
    db: AsyncSession = Depends(get_db),
    email_sender: EmailSenderInterface = Depends(get_accounts_email_notificator),
) -> MessageResponseSchema:
    """
    Endpoint to activate a user's account.

    This endpoint verifies the activation token for a user by checking that the token record exists
    and that it has not expired. If the token is valid and the user's account is not already active,
    the user's account is activated and the activation token is deleted. If the token is invalid, expired,
    or if the account is already active, an HTTP 400 error is raised.

    Args:
        activation_token: User activation token from the query parameters.
        db (AsyncSession): The asynchronous database session.
        email_sender (EmailSenderInterface): The asynchronous email sender.

    Returns:
        MessageResponseSchema: A response message confirming successful activation.

    Raises:
        HTTPException:
            - 400 Bad Request if the activation token is invalid or expired.
            - 400 Bad Request if the user account is already active.
    """
    stmt = (
        select(ActivationTokenModel)
        .options(joinedload(ActivationTokenModel.user))
        .join(UserModel)
        .where(ActivationTokenModel.token == activation_token)
    )
    result = await db.execute(stmt)
    token_record = result.scalars().first()

    now_utc = datetime.now(timezone.utc)

    if (
        not token_record
        or cast(datetime, token_record.expires_at).replace(tzinfo=timezone.utc)
        < now_utc
    ):
        if token_record:
            await db.delete(token_record)
            await db.commit()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid or expired activation token.",
        )

    user = token_record.user
    if user.is_active:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="This account is already activated.",
        )

    user.is_active = True
    await db.delete(token_record)
    await db.commit()

    login_link = f"http://127.0.0.1:8000{settings.API_VERSION_PREFIX}/accounts/login/"

    await email_sender.send_activation_complete_email(str(user.email), login_link)

    return MessageResponseSchema(message="Successfully activated your account.")


@router.post(
    "/activation/resend/",
    response_model=MessageResponseSchema,
    summary="Resend an activation link",
    description="Send a new activation link to the user's email for account activation.",
    status_code=status.HTTP_200_OK,
    responses={
        500: {
            "description": "Internal server error.",
            "content": {"application/json": {"examples": {"Internal server error."}}},
        }
    },
)
async def resend_activation_link(
    user_email: ResendActivationLinkResponseSchema,
    db: AsyncSession = Depends(get_db),
    email_sender: EmailSenderInterface = Depends(get_accounts_email_notificator),
):
    """
    Endpoint to send an activation link to the user's email for account activation.

    This endpoint checks whether a user account exists and is not yet activated.
    It verifies the presence and validity of an activation token for the account.

    If a valid activation token already exists, a new token is not created and no new
    activation link is generated. If the token is missing or invalid, it is removed,
    a new activation token is created, a new activation link is generated, and sent to
    the user's email.

    Args:
        user_email (ResendActivationLinkResponseSchema): User email.
        db (AsyncSession): The asynchronous database session.
        email_sender (EmailSenderInterface): The asynchronous email sender.

    Returns:
        MessageResponseSchema: A response message.

    Raises:
        HTTPException:
            - 500 Internal Server Error if an error occurs during activation token creation
    """
    stmt = (
        select(UserModel)
        .where(UserModel.email == user_email.email)
        .where(UserModel.is_active == False)
    )
    result = await db.execute(stmt)
    existing_user = result.scalars().first()

    if existing_user is None:
        return MessageResponseSchema(
            message="If an account with this email exists, "
            "an activation link has been sent to your email."
        )

    stmt = select(ActivationTokenModel).where(
        ActivationTokenModel.user_id == existing_user.id
    )
    result = await db.execute(stmt)
    token_record = result.scalars().first()

    now_utc = datetime.now(timezone.utc)

    if token_record:
        if (
            cast(datetime, token_record.expires_at).replace(tzinfo=timezone.utc)
            > now_utc
        ):
            return MessageResponseSchema(
                message="If an account with this email exists, "
                "an activation link has been sent to your email."
            )

        await db.delete(token_record)
        await db.commit()

    try:
        activation_token = ActivationTokenModel(user_id=existing_user.id)
        db.add(activation_token)
        await db.commit()
    except SQLAlchemyError:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Internal server error.",
        )

    activation_link = (
        f"http://127.0.0.1:8000"
        f"{settings.API_VERSION_PREFIX}"
        f"/accounts/activate/?activation_token={activation_token.token}"
    )

    await email_sender.send_activation_email(existing_user.email, activation_link)

    return MessageResponseSchema(
        message="If an account with this email exists, "
        "an activation link has been sent to your email."
    )


@router.post(
    "/login/",
    response_model=UserLoginResponseSchema,
    summary="User Login",
    description="Authenticate a user and return access and refresh tokens.",
    status_code=status.HTTP_201_CREATED,
    responses={
        401: {
            "description": "Unauthorized - Invalid email or password.",
            "content": {
                "application/json": {
                    "example": {"detail": "Invalid email or password."}
                }
            },
        },
        403: {
            "description": "Forbidden - User account is not activated.",
            "content": {
                "application/json": {
                    "example": {"detail": "User account is not activated."}
                }
            },
        },
        500: {
            "description": "Internal Server Error - An error occurred while processing the request.",
            "content": {
                "application/json": {
                    "example": {
                        "detail": "An error occurred while processing the request."
                    }
                }
            },
        },
    },
)
async def login_user(
    login_data: UserLoginRequestSchema,
    db: AsyncSession = Depends(get_db),
    settings: BaseAppSettings = Depends(get_settings),
    jwt_manager: JWTAuthManagerInterface = Depends(get_jwt_auth_manager),
) -> UserLoginResponseSchema:
    """
    Endpoint for user login.

    Authenticates a user using their email and password.
    If authentication is successful, creates a new refresh token and returns both access and refresh tokens.

    Args:
        login_data (UserLoginRequestSchema): The login credentials.
        db (AsyncSession): The asynchronous database session.
        settings (BaseAppSettings): The application settings.
        jwt_manager (JWTAuthManagerInterface): The JWT authentication manager.

    Returns:
        UserLoginResponseSchema: A response containing the access and refresh tokens.

    Raises:
        HTTPException:
            - 401 Unauthorized if the email or password is invalid.
            - 403 Forbidden if the user account is not activated.
            - 500 Internal Server Error if an error occurs during token creation.
    """
    stmt = select(UserModel).filter_by(email=login_data.email)
    result = await db.execute(stmt)
    user = result.scalars().first()

    if not user or not user.verify_password(login_data.password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )

    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User account is not activated.",
        )

    jwt_refresh_token = jwt_manager.create_refresh_token({"user_id": user.id})

    try:
        refresh_token = RefreshTokenModel.create(
            user_id=user.id,
            days_valid=settings.LOGIN_TIME_DAYS,
            token=jwt_refresh_token,
        )
        db.add(refresh_token)
        await db.flush()
        await db.commit()
    except SQLAlchemyError:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An error occurred while processing the request.",
        )

    jwt_access_token = jwt_manager.create_access_token({"user_id": user.id})
    return UserLoginResponseSchema(
        access_token=jwt_access_token,
        refresh_token=jwt_refresh_token,
    )


@router.post(
    "/logout/",
    response_model=MessageResponseSchema,
    summary="User Logout",
    description="Logs out the authenticated user from all sessions by removing all refresh tokens.",
    status_code=status.HTTP_200_OK,
    responses={
        401: {
            "description": "Unauthorized - Token has expired or Invalid token or User does not exist",
            "content": {
                "application/json": {
                    "examples": {
                        "token has expired": {
                            "summary": "Token has expired.",
                            "value": {"detail": "Token has expired"},
                        },
                        "Invalid token": {
                            "summary": "Invalid token.",
                            "value": {"detail": "Invalid token."},
                        },
                        "User does not exist": {
                            "summary": "User does not exist.",
                            "value": {"detail": "User does not exist."},
                        },
                    }
                }
            },
        },
        500: {
            "description": "Internal Server Error - An error occurred while processing the request.",
            "content": {
                "application/json": {
                    "example": {
                        "detail": "An error occurred while processing the request."
                    }
                }
            },
        },
    },
)
async def logout(
    auth: HTTPAuthorizationCredentials = Depends(oauth2_scheme),
    db: AsyncSession = Depends(get_db),
    jwt_manager: JWTAuthManagerInterface = Depends(get_jwt_auth_manager),
) -> MessageResponseSchema:
    """
    Endpoint for log out Authenticated user.

    Logs out the authenticated user from all sessions by removing all refresh tokens from database.

    Args:
        auth (HTTPAuthorizationCredentials): Authorization credentials extracted from the Authorization header
        using the OAuth2 scheme. Contains the Bearer access token.
        db (AsyncSession): The asynchronous database session.
        jwt_manager (JWTAuthManagerInterface): The JWT authentication manager.

    Returns:
           MessageResponseSchema: A response message.

    Raises:
        HTTPException:
            - 401 Unauthorized if token has expired or invalid or user does not exist.
            - 500 Internal Server Error - An error occurred while processing the request.
    """

    token = auth.credentials

    try:
        decoded_token = jwt_manager.decode_access_token(token)
        user_id = decoded_token.get("user_id")
    except BaseSecurityError as error:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=str(error),
        )

    stmt = select(UserModel).filter_by(id=user_id)
    result = await db.execute(stmt)
    existing_user = result.scalars().first()

    if not existing_user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User does not exist.",
        )

    try:
        await db.execute(
            delete(RefreshTokenModel).where(RefreshTokenModel.user_id == user_id)
        )
        await db.commit()
    except SQLAlchemyError:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Internal server error.",
        )

    return MessageResponseSchema(message="User logged out.")


@router.post(
    "/refresh/",
    response_model=TokenRefreshResponseSchema,
    summary="Refresh Access Token",
    description="Refresh the access token using a valid refresh token.",
    status_code=status.HTTP_200_OK,
    responses={
        400: {
            "description": "Bad Request - The provided refresh token is invalid or expired.",
            "content": {
                "application/json": {"example": {"detail": "Token has expired."}}
            },
        },
        401: {
            "description": "Unauthorized - Refresh token not found or User not found",
            "content": {
                "application/json": {
                    "examples": {
                        "refresh token not found": {
                            "summary": "Refresh token not found.",
                            "value": {"detail": "Refresh token not found"},
                        },
                        "user not found": {
                            "summary": "User not found.",
                            "value": {"detail": "User not found"},
                        },
                    }
                },
            },
        },
        404: {
            "description": "Not Found - The user associated with the token does not exist.",
            "content": {"application/json": {"example": {"detail": "User not found."}}},
        },
    },
)
async def refresh_access_token(
    token_data: TokenRefreshRequestSchema,
    db: AsyncSession = Depends(get_db),
    jwt_manager: JWTAuthManagerInterface = Depends(get_jwt_auth_manager),
) -> TokenRefreshResponseSchema:
    """
    Endpoint to refresh an access token.

    Validates the provided refresh token, extracts the user ID from it, and issues
    a new access token. If the token is invalid or expired, an error is returned.

    Args:
        token_data (TokenRefreshRequestSchema): Contains the refresh token.
        db (AsyncSession): The asynchronous database session.
        jwt_manager (JWTAuthManagerInterface): JWT authentication manager.

    Returns:
        TokenRefreshResponseSchema: A new access token.

    Raises:
        HTTPException:
            - 400 Bad Request if the token is invalid or expired.
            - 401 Unauthorized if the refresh token is not found or if the user associated with the token does not exist.
    """
    try:
        decoded_token = jwt_manager.decode_refresh_token(token_data.refresh_token)
        user_id = decoded_token.get("user_id")
    except BaseSecurityError as error:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(error),
        )

    stmt = select(RefreshTokenModel).filter_by(token=token_data.refresh_token)
    result = await db.execute(stmt)
    refresh_token_record = result.scalars().first()
    if not refresh_token_record:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Refresh token not found.",
        )

    stmt = select(UserModel).filter_by(id=user_id)
    result = await db.execute(stmt)
    user = result.scalars().first()
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found.",
        )

    new_access_token = jwt_manager.create_access_token({"user_id": user_id})

    return TokenRefreshResponseSchema(access_token=new_access_token)


@router.patch(
    "/change-password/",
    response_model=MessageResponseSchema,
    summary="Change user password",
    description="Change password for the authenticated user.",
    status_code=status.HTTP_200_OK,
    responses={
        400: {
            "description": "New password can't be the same as old password.",
            "content": {
                "application/json": {
                    "example": {
                        "detail": "New password can't be the same as old password."
                    }
                }
            },
        },
        401: {
            "description": "Unauthorized - Invalid or expired access token or User not found",
            "content": {
                "application/json": {
                    "examples": {
                        "invalid access token": {
                            "summary": "Invalid token.",
                            "value": {"detail": "Invalid token."},
                        },
                        "token has expired": {
                            "summary": "Token has expired.",
                            "value": {"detail": "Token has expired."},
                        },
                        "user not found": {
                            "summary": "User not found.",
                            "value": {"detail": "User not found."},
                        },
                        "incorrect old password": {
                            "summary": "Incorrect old password.",
                            "value": {"detail": "Incorrect old password."},
                        },
                    }
                },
            },
        },
        500: {
            "description": "Internal Server Error - An error occurred during change password.",
            "content": {
                "application/json": {
                    "example": {"detail": "An error occurred during change password."}
                }
            },
        },
    },
)
async def change_password(
    data: ChangePasswordRequestSchema,
    auth: HTTPAuthorizationCredentials = Depends(oauth2_scheme),
    db: AsyncSession = Depends(get_db),
    jwt_manager: JWTAuthManagerInterface = Depends(get_jwt_auth_manager),
):
    """
    Change password for the authenticated user.

    Validates the access token and retrieves the user. If the token is valid and the user exists,
    verifies the old password and ensures the new password is different. All existing refresh tokens
    for the user are invalidated, and the password is updated.

    Args:
        auth (HTTPAuthorizationCredentials): Authorization credentials extracted from the Authorization header
        using the OAuth2 scheme. Contains the Bearer access token.
        data (ChangePasswordRequestSchema): Request data containing,
        old_password, and new_password.
        db (AsyncSession): Asynchronous database session.
        jwt_manager (JWTAuthManagerInterface): JWT authentication manager.

    Returns:
        MessageResponseSchema: Confirmation message indicating successful password change.

    Raises:
        HTTPException:
            - 400 Bad Request: New password is the same as the old password.
            - 401 Unauthorized: Invalid or expired token, user not found, or incorrect old password.
            - 500 Internal Server Error: Unexpected error during password update.
    """
    token = auth.credentials

    try:
        decoded_token = jwt_manager.decode_access_token(token)
        user_id = decoded_token.get("user_id")
    except BaseSecurityError as error:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=str(error),
        )

    stmt = select(UserModel).filter_by(id=user_id)
    result = await db.execute(stmt)
    user = result.scalars().first()
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found.",
        )

    if not user.verify_password(raw_password=data.old_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Incorrect old password"
        )
    if user.verify_password(raw_password=data.new_password):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="New password can't be the same as old password.",
        )

    try:
        await db.execute(
            delete(RefreshTokenModel).where(RefreshTokenModel.user_id == user_id)
        )
        user.password = data.new_password
        await db.commit()
        await db.refresh(user)
    except SQLAlchemyError as e:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An error occurred during change password.",
        ) from e

    return MessageResponseSchema(message=f"Password changed successfully.")


@router.post(
    "/password-reset/request/",
    response_model=MessageResponseSchema,
    summary="Request Password Reset Token",
    description=(
        "Allows a user to request a password reset token. If the user exists and is active, "
        "a new token will be generated and any existing tokens will be invalidated."
    ),
    status_code=status.HTTP_200_OK,
)
async def request_password_reset_token(
    data: PasswordResetRequestSchema,
    db: AsyncSession = Depends(get_db),
    email_sender: EmailSenderInterface = Depends(get_accounts_email_notificator),
) -> MessageResponseSchema:
    """
    Endpoint to request a password reset token.

    If the user exists and is active, invalidates any existing password reset tokens and generates a new one.
    Always responds with a success message to avoid leaking user information.

    Args:
        data (PasswordResetRequestSchema): The request data containing the user's email.
        db (AsyncSession): The asynchronous database session.
        email_sender (EmailSenderInterface): The asynchronous email sender.

    Returns:
        MessageResponseSchema: A success message indicating that instructions will be sent.
    """
    stmt = select(UserModel).filter_by(email=data.email)
    result = await db.execute(stmt)
    user = result.scalars().first()

    if not user or not user.is_active:
        return MessageResponseSchema(
            message="If you are registered, you will receive an email with instructions."
        )

    await db.execute(
        delete(PasswordResetTokenModel).where(
            PasswordResetTokenModel.user_id == user.id
        )
    )

    reset_token = PasswordResetTokenModel(user_id=cast(int, user.id))
    db.add(reset_token)
    await db.commit()

    password_reset_complete_link = (
        f"http://127.0.0.1:8000"
        f"{settings.API_VERSION_PREFIX}"
        f"/accounts/password-reset-complete/"
    )

    await email_sender.send_password_reset_email(
        str(data.email), password_reset_complete_link
    )

    return MessageResponseSchema(
        message="If you are registered, you will receive an email with instructions."
    )


@router.post(
    "/reset-password/complete/",
    response_model=MessageResponseSchema,
    summary="Reset User Password",
    description="Reset a user's password if a valid token is provided.",
    status_code=status.HTTP_200_OK,
    responses={
        400: {
            "description": (
                "Bad Request - The provided email or token is invalid, "
                "the token has expired, or the user account is not active."
            ),
            "content": {
                "application/json": {
                    "examples": {
                        "invalid_email_or_token": {
                            "summary": "Invalid Email or Token",
                            "value": {"detail": "Invalid email or token."},
                        },
                        "expired_token": {
                            "summary": "Expired Token",
                            "value": {"detail": "Invalid email or token."},
                        },
                    }
                }
            },
        },
        500: {
            "description": "Internal Server Error - An error occurred while resetting the password.",
            "content": {
                "application/json": {
                    "example": {
                        "detail": "An error occurred while resetting the password."
                    }
                }
            },
        },
    },
)
async def reset_password(
    data: PasswordResetCompleteRequestSchema,
    db: AsyncSession = Depends(get_db),
    email_sender: EmailSenderInterface = Depends(get_accounts_email_notificator),
) -> MessageResponseSchema:
    """
    Endpoint for resetting a user's password.

    Validates the token and updates the user's password if the token is valid and not expired.
    Deletes the token after a successful password reset.

    Args:
        data (PasswordResetCompleteRequestSchema): The request data containing the user's email,
         token, and new password.
        db (AsyncSession): The asynchronous database session.
        email_sender (EmailSenderInterface): The asynchronous email sender.

    Returns:
        MessageResponseSchema: A response message indicating successful password reset.

    Raises:
        HTTPException:
            - 400 Bad Request if the email or token is invalid, or the token has expired.
            - 500 Internal Server Error if an error occurs during the password reset process.
    """
    stmt = select(UserModel).filter_by(email=data.email)
    result = await db.execute(stmt)
    user = result.scalars().first()
    if not user or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid email or token."
        )

    stmt = select(PasswordResetTokenModel).filter_by(user_id=user.id)
    result = await db.execute(stmt)
    token_record = result.scalars().first()

    if not token_record or token_record.token != data.token:
        if token_record:
            await db.run_sync(lambda s: s.delete(token_record))
            await db.commit()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid email or token."
        )

    expires_at = cast(datetime, token_record.expires_at).replace(tzinfo=timezone.utc)
    if expires_at < datetime.now(timezone.utc):
        await db.run_sync(lambda s: s.delete(token_record))
        await db.commit()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid email or token."
        )

    try:
        user.password = data.password
        await db.run_sync(lambda s: s.delete(token_record))
        await db.commit()
    except SQLAlchemyError:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An error occurred while resetting the password.",
        )

    login_link = f"http://127.0.0.1:8000{settings.API_VERSION_PREFIX}/accounts/login/"

    await email_sender.send_password_reset_complete_email(str(data.email), login_link)

    return MessageResponseSchema(message="Password reset successfully.")


@router.get(
    "/groups/",
    response_model=GroupListResponseSchema,
    summary="Get all user groups",
    description="Retrieve a list of all user groups.",
    responses={
        401: {
            "description": "Unauthorized - Token issues or user not found",
            "content": {
                "application/json": {
                    "examples": {
                        "token_expired": {
                            "summary": "Token has expired",
                            "value": {"detail": "Token has expired"},
                        },
                        "invalid_token": {
                            "summary": "Invalid token",
                            "value": {"detail": "Invalid token"},
                        },
                        "user_not_found": {
                            "summary": "User does not exist",
                            "value": {"detail": "User does not exist"},
                        },
                    }
                }
            },
        },
        403: {
            "description": "Forbidden - User does not have enough permissions.",
            "content": {
                "application/json": {"example": {"detail": "Not enough permissions"}}
            },
        },
    },
)
async def get_groups(
    current_user: UserModel = AdminOnly,
    db: AsyncSession = Depends(get_db),
):
    """
    Retrieve all user groups.

    This endpoint returns all available user groups from the database.
    Only users with admin privileges can perform this action.

    Args:
        current_user (UserModel): Authenticated user with required permissions.
        db (AsyncSession): The asynchronous database session.

    Returns:
        GroupListResponseSchema:  A list of user groups or empty list if
        no user groups exist.

    Raises:
        HTTPException:
            - 401 Unauthorized if token has expired or invalid or user does not exist.
            - 403 Forbidden - User does not have enough permissions.
    """
    stmt = select(UserGroupModel)
    result = await db.execute(stmt)
    groups = result.scalars().all()

    return GroupListResponseSchema(groups=list(groups))


@router.patch(
    "/users/{user_id}/group/",
    response_model=MessageResponseSchema,
    summary="Update a user group",
    description="Manually update a user group.",
    responses={
        401: {
            "description": "Unauthorized - Token issues or user not found",
            "content": {
                "application/json": {
                    "examples": {
                        "token_expired": {
                            "summary": "Token has expired",
                            "value": {"detail": "Token has expired"},
                        },
                        "invalid_token": {
                            "summary": "Invalid token",
                            "value": {"detail": "Invalid token"},
                        },
                        "user_not_found": {
                            "summary": "User does not exist",
                            "value": {"detail": "User does not exist"},
                        },
                    }
                }
            },
        },
        403: {
            "description": "Forbidden - User does not have enough permissions.",
            "content": {
                "application/json": {"example": {"detail": "Not enough permissions"}}
            },
        },
        404: {
            "description": "Not found - User group not found or User not found.",
            "content": {
                "application/json": {
                    "examples": {
                        "User group not found": {
                            "summary": "User group not found",
                            "value": {"detail": "User group not found."},
                        },
                        "User not found": {
                            "summary": "User not found",
                            "value": {"detail": "User not found."},
                        },
                    }
                }
            },
        },
        500: {
            "description": "Internal Server Error - An error occurred while changing the user's group.",
            "content": {
                "application/json": {
                    "example": {
                        "detail": "An error occurred while changing the user's group."
                    }
                }
            },
        },
    },
)
async def update_user_group(
    user_id: int,
    group_id: int,
    current_user: UserModel = AdminOnly,
    db: AsyncSession = Depends(get_db),
):
    """
    Manually update a user group.
    Only users admin privileges can perform this action.

    Args:
        user_id (int): The unique identifier of the user.
        group_id (int): The unique identifier of the user group.
        current_user (UserModel): Authenticated user with required permissions.
        db (AsyncSession): The asynchronous database session.

    Returns:
        MessageResponseSchema:
            - "User group changed successfully"
            - "User already has this group"

    Raises:
        HTTPException:
            - 401 Unauthorized if token has expired or invalid or user does not exist.
            - 403 Forbidden - User does not have enough permissions.
            - 404 Not Found if a user or a group was not found.
            - 500 Internal Server Error if an error changing the user's group.
    """
    stmt = select(UserGroupModel).where(UserGroupModel.id == group_id)
    result = await db.execute(stmt)
    group = result.scalar_one_or_none()

    if group is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="User group not found."
        )

    stmt = select(UserModel).where(UserModel.id == user_id)
    result = await db.execute(stmt)
    user = result.scalar_one_or_none()

    if user is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="User not found."
        )

    if user.group_id == group_id:
        return MessageResponseSchema(message="User already has this group.")

    try:
        user.group_id = group_id
        await db.commit()
        await db.refresh(user)
    except SQLAlchemyError:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An error occurred while changing the user's group.",
        )

    return MessageResponseSchema(message=f"User group changed successfully.")


@router.patch(
    "/users/{user_id}/activate/",
    response_model=MessageResponseSchema,
    summary="Manually activate user",
    description="Activate a user account manually",
    responses={
        401: {
            "description": "Unauthorized - Token issues or user not found",
            "content": {
                "application/json": {
                    "examples": {
                        "token_expired": {
                            "summary": "Token has expired",
                            "value": {"detail": "Token has expired"},
                        },
                        "invalid_token": {
                            "summary": "Invalid token",
                            "value": {"detail": "Invalid token"},
                        },
                        "user_not_found": {
                            "summary": "User does not exist",
                            "value": {"detail": "User does not exist"},
                        },
                    }
                }
            },
        },
        403: {
            "description": "Forbidden - User does not have enough permissions.",
            "content": {
                "application/json": {"example": {"detail": "Not enough permissions"}}
            },
        },
        404: {
            "description": "Not Found - User not found.",
            "content": {"application/json": {"example": {"detail": "User not found."}}},
        },
        409: {
            "description": "Conflict - User account is already activated.",
            "content": {
                "application/json": {
                    "example": {"detail": "User account is already activated."}
                }
            },
        },
        500: {
            "description": "Internal Server Error - An error occurred while activating the user.",
            "content": {
                "application/json": {
                    "example": {
                        "detail": "An error occurred while activating the user."
                    }
                }
            },
        },
    },
)
async def manually_activate_user(
    user_id: int,
    current_user: UserModel = AdminOnly,
    db: AsyncSession = Depends(get_db),
):
    """
    Manually activate user.
    Only users admin privileges can perform this action.

    Args:
        user_id (int): The unique identifier of the user.
        current_user (UserModel): Authenticated user with required permissions.
        db (AsyncSession): The asynchronous database session.

    Returns:
        MessageResponseSchema:
            - "User activated successfully"

    Raises:
        HTTPException:
            - 401 Unauthorized if token has expired or invalid or user does not exist.
            - 403 Forbidden - User does not have enough permissions.
            - 404 Not Found if a user was not found.
            - 409 Conflict - User account is already activated.
            - 500 Internal Server Error if an error while activation the user.
    """
    stmt = select(UserModel).where(UserModel.id == user_id)
    result = await db.execute(stmt)
    user = result.scalar_one_or_none()

    if user is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="User not found."
        )

    if user.is_active:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="User account is already activated.",
        )

    try:
        user.is_active = True
        await db.commit()
        await db.refresh(user)
    except SQLAlchemyError:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An error occurred while activating the user.",
        )

    return MessageResponseSchema(message=f"User activated successfully.")
