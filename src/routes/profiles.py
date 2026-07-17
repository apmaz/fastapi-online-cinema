from datetime import date

from fastapi import Form, UploadFile, File, HTTPException, Depends, APIRouter
from fastapi.security import HTTPBearer
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession
from starlette import status

from models import GenderEnum
from src.config.dependencies import get_s3_storage_client
from src.exceptions import S3FileUploadError
from src.models import UserModel, UserProfileModel
from src.schemas import UserProfileResponseSchema
from src.security.permissions import AnyAuthenticatedUser, AdminOnly
from src.storages import S3StorageInterface
from src.validators.profile import (
    validate_name,
    validate_birth_date,
    validate_gender,
    validate_info,
    validate_image,
)

from src.database import get_sqlite_db as get_db
from src.config import get_settings

settings = get_settings()
router = APIRouter()
oauth2_scheme = HTTPBearer()


def check_field(
    first_name: str | None = Form(None),
    last_name: str | None = Form(None),
    date_of_birth: date | None = Form(None),
    gender: GenderEnum | None = Form(None),
    info: str | None = Form(None),
    avatar: UploadFile | None = File(None),
) -> dict:
    try:
        fields_data = {}

        if first_name:
            validate_name(first_name)
            fields_data["first_name"] = first_name.lower()
        if last_name:
            validate_name(last_name)
            fields_data["last_name"] = last_name.lower()
        if date_of_birth:
            validate_birth_date(date_of_birth)
            fields_data["date_of_birth"] = date_of_birth
        if gender:
            validate_gender(gender)
            fields_data["gender"] = gender
        if info:
            validate_info(info)
            fields_data["info"] = info
        if avatar:
            validate_image(avatar)
            fields_data["avatar"] = avatar

    except ValueError as e:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(e))

    return fields_data


@router.get(
    "/me/",
    response_model=UserProfileResponseSchema,
    summary="Get user profile",
    description="Retrieve current user profile",
    responses={
        401: {
            "description": "Unauthorized - Token issues or user not found.",
            "content": {
                "application/json": {
                    "examples": {
                        "token_expired": {
                            "summary": "Token has expired.",
                            "value": {"detail": "Token has expired."},
                        },
                        "invalid_token": {
                            "summary": "Invalid token.",
                            "value": {"detail": "Invalid token."},
                        },
                    }
                }
            },
        },
        403: {
            "description": "Forbidden - User does not have enough permissions.",
            "content": {
                "application/json": {"example": {"detail": "Not enough permissions."}}
            },
        },
        404: {
            "description": "Not Found - User's profile not found.",
            "content": {
                "application/json": {"example": {"detail": "User's profile not found"}}
            },
        },
    },
)
async def get_user_profile(
    db: AsyncSession = Depends(get_db),
    current_user: UserModel = AnyAuthenticatedUser,
) -> UserProfileResponseSchema:
    """
    Retrieve the current user's profile information.

    Only authenticated users can perform this action.

    Args:
        db (AsyncSession): The asynchronous database session.
        current_user (UserModel): The authenticated user.

    Returns:
        UserProfileResponseSchema: The current user's profile information.

    Raises:
        HTTPException:
            - 401 Unauthorized: Token is expired, invalid, or authentication failed.
            - 403 Forbidden: User does not have sufficient permissions.
            - 404 Not Found: The user's profile was not found.
    """

    stmt = select(UserProfileModel).where(UserProfileModel.user_id == current_user.id)
    result = await db.execute(stmt)
    profile = result.scalar_one_or_none()

    if profile is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="User's profile not found"
        )

    return UserProfileResponseSchema.model_validate(profile)


@router.patch(
    "/me/",
    response_model=UserProfileResponseSchema,
    summary="Update user profile",
    description="Update current user's profile",
    responses={
        400: {
            "description": "Invalid input data.",
            "content": {
                "application/json": {"example": {"detail": "Invalid input data."}}
            },
        },
        401: {
            "description": "Unauthorized - Token issues or user not found.",
            "content": {
                "application/json": {
                    "examples": {
                        "token_expired": {
                            "summary": "Token has expired.",
                            "value": {"detail": "Token has expired."},
                        },
                        "invalid_token": {
                            "summary": "Invalid token.",
                            "value": {"detail": "Invalid token."},
                        },
                    }
                }
            },
        },
        403: {
            "description": "Forbidden - User does not have enough permissions or is not active.",
            "content": {
                "application/json": {
                    "examples": {
                        "User does not have enough permissions": {
                            "summary": "User does not have enough permissions",
                            "value": {
                                "detail": "User does not have enough permissions"
                            },
                        },
                        "User is not active": {
                            "summary": "User is not active.",
                            "value": {"detail": "User is not active."},
                        },
                    }
                }
            },
        },
        404: {
            "description": "Not Found - User's profile not found.",
            "content": {
                "application/json": {"example": {"detail": "User's profile not found."}}
            },
        },
        500: {
            "description": "Internal Server Error - Failed to upload avatar. Please try again later.",
            "content": {
                "application/json": {
                    "example": {
                        "detail": "Failed to upload avatar. Please try again later."
                    }
                }
            },
        },
    },
)
async def update_user_profile(
    db: AsyncSession = Depends(get_db),
    current_user: UserModel = AnyAuthenticatedUser,
    user_data: dict = Depends(check_field),
    s3_storage_client: S3StorageInterface = Depends(get_s3_storage_client),
) -> UserProfileResponseSchema:
    """
    Update and retrieve the current user's profile information.

    Only authenticated users can perform this action.

    Args:
        db (AsyncSession): The asynchronous database session.
        current_user (UserModel): The authenticated user.
        user_data (dict): The user's information for updating.
        s3_storage_client (S3StorageInterface): The S3StorageInterface for saving images.


    Returns:
        UserProfileResponseSchema: The current user's profile information.

    Raises:
        HTTPException:
            - 400 Bad Request if invalid input data.
            - 401 Unauthorized if token has expired or is invalid.
            - 403 Forbidden if the user does not have enough permissions or is not active.
            - 404 Not Found if the user's profile is not found.
            - 500 Internal Server Error if avatar upload fails.
    """

    stmt = select(UserProfileModel).where(UserProfileModel.user_id == current_user.id)
    result = await db.execute(stmt)
    profile = result.scalar_one_or_none()

    if profile is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User's profile not found",
        )

    if not current_user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User is not active",
        )

    for field, value in user_data.items():
        if field != "avatar":
            setattr(profile, field, value)
        else:
            user_id = int(current_user.id)
            avatar_key = f"avatar/{user_id}_avatar.{value.filename.split('.')[-1]}"
            contents = await value.read()

            try:
                await s3_storage_client.upload_file(
                    file_name=avatar_key, file_data=contents
                )
            except S3FileUploadError:
                raise HTTPException(
                    status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                    detail="Failed to upload avatar. Please try again later.",
                )

            avatar_url = await s3_storage_client.get_file_url(avatar_key)
            setattr(profile, field, avatar_url)

    try:
        await db.commit()
        await db.refresh(profile)
    except SQLAlchemyError:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid input data."
        )

    return UserProfileResponseSchema.model_validate(profile)


@router.get(
    "/{user_id}/admin/",
    response_model=UserProfileResponseSchema,
    summary="Get user profile by ID",
    description="Retrieve user profile by user ID",
    responses={
        401: {
            "description": "Unauthorized - Token issues or user not found.",
            "content": {
                "application/json": {
                    "examples": {
                        "token_expired": {
                            "summary": "Token has expired.",
                            "value": {"detail": "Token has expired."},
                        },
                        "invalid_token": {
                            "summary": "Invalid token.",
                            "value": {"detail": "Invalid token."},
                        },
                    }
                }
            },
        },
        403: {
            "description": "Forbidden - User does not have enough permissions.",
            "content": {
                "application/json": {"example": {"detail": "Not enough permissions."}}
            },
        },
        404: {
            "description": "Not Found - User's profile not found or user not found.",
            "content": {
                "application/json": {
                    "examples": {
                        "User's profile not found": {
                            "summary": "User's profile not found.",
                            "value": {"detail": "User's profile not found."},
                        },
                        "User not found": {
                            "summary": "User not found.",
                            "value": {"detail": "User not found."},
                        },
                    }
                }
            },
        },
    },
)
async def get_user_profile_for_admin(
    user_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: UserModel = AdminOnly,
) -> UserProfileResponseSchema:
    """
    Retrieve profile information by user ID.

    Only Admin users can perform this action.

    Args:
        user_id (int): The user's ID.
        db (AsyncSession): The asynchronous database session.
        current_user (UserModel): The admin user.

    Returns:
        Returns:
            UserProfileResponseSchema: The requested user's profile information.

    Raises:
        HTTPException:
            - 401 Unauthorized: Token is expired, invalid, or authentication failed.
            - 403 Forbidden: User does not have sufficient permissions.
            - 404 Not Found: The user or the user's profile was not found.
    """

    stmt = select(UserModel).where(UserModel.id == user_id)
    result = await db.execute(stmt)
    user = result.scalar_one_or_none()

    if user is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="User not found"
        )

    stmt = select(UserProfileModel).where(UserProfileModel.user_id == user_id)
    result = await db.execute(stmt)
    profile = result.scalar_one_or_none()

    if profile is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="User's profile not found"
        )

    return UserProfileResponseSchema.model_validate(profile)


@router.patch(
    "/{user_id}/admin/",
    response_model=UserProfileResponseSchema,
    summary="Update user profile by ID",
    description="Update user's profile by user ID",
    responses={
        400: {
            "description": "Invalid input data.",
            "content": {
                "application/json": {"example": {"detail": "Invalid input data."}}
            },
        },
        401: {
            "description": "Unauthorized - Token issues or user not found.",
            "content": {
                "application/json": {
                    "examples": {
                        "token_expired": {
                            "summary": "Token has expired.",
                            "value": {"detail": "Token has expired."},
                        },
                        "invalid_token": {
                            "summary": "Invalid token.",
                            "value": {"detail": "Invalid token."},
                        },
                    }
                }
            },
        },
        403: {
            "description": "Forbidden - User does not have enough permissions or is not active.",
            "content": {
                "application/json": {
                    "examples": {
                        "User does not have enough permissions": {
                            "summary": "User does not have enough permissions",
                            "value": {
                                "detail": "User does not have enough permissions"
                            },
                        },
                        "User is not active": {
                            "summary": "User is not active.",
                            "value": {"detail": "User is not active."},
                        },
                    }
                }
            },
        },
        404: {
            "description": "Not found - User's profile not found or user not found.",
            "content": {
                "application/json": {
                    "examples": {
                        "User's profile not found.": {
                            "summary": "User's profile not found.",
                            "value": {"detail": "User's profile not found."},
                        },
                        "User not found.": {
                            "summary": "User not found.",
                            "value": {"detail": "User not found."},
                        },
                    }
                }
            },
        },
        500: {
            "description": "Internal Server Error - Failed to upload avatar. Please try again later.",
            "content": {
                "application/json": {
                    "example": {
                        "detail": "Failed to upload avatar. Please try again later."
                    }
                }
            },
        },
    },
)
async def update_user_profile_for_admin(
    user_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: UserModel = AdminOnly,
    user_data: dict = Depends(check_field),
    s3_storage_client: S3StorageInterface = Depends(get_s3_storage_client),
) -> UserProfileResponseSchema:
    """
    Update and retrieve the user's profile information by ID.

    Only Admin users can perform this action.

    Args:
        user_id: The ID of the user to update.
        db (AsyncSession): The asynchronous database session.
        current_user (UserModel): The admin user.
        user_data (dict): The user's information for updating.
        s3_storage_client (S3StorageInterface): The S3StorageInterface for saving images.


    Returns:
        UserProfileResponseSchema: The user's profile information.

    Raises:
        HTTPException:
            - 400 Bad Request if invalid input data.
            - 401 Unauthorized if token has expired or is invalid.
            - 403 Forbidden if the user does not have enough permissions or is not active.
            - 404 Not Found if the user or the user's profile is not found.
            - 500 Internal Server Error if avatar upload fails.
    """

    stmt = select(UserModel).where(UserModel.id == user_id)
    result = await db.execute(stmt)
    user = result.scalar_one_or_none()

    if user is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="User not found."
        )

    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User is not active.",
        )

    stmt = select(UserProfileModel).where(UserProfileModel.user_id == user_id)
    result = await db.execute(stmt)
    profile = result.scalar_one_or_none()

    if profile is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User's profile not found.",
        )

    for field, value in user_data.items():
        if field != "avatar":
            setattr(profile, field, value)
        else:
            target_user_id = int(user_id)
            avatar_key = (
                f"avatar/{target_user_id}_avatar.{value.filename.split('.')[-1]}"
            )
            contents = await value.read()

            try:
                await s3_storage_client.upload_file(
                    file_name=avatar_key, file_data=contents
                )
            except S3FileUploadError:
                raise HTTPException(
                    status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                    detail="Failed to upload avatar. Please try again later.",
                )

            avatar_url = await s3_storage_client.get_file_url(avatar_key)
            setattr(profile, field, avatar_url)

    try:
        await db.commit()
        await db.refresh(profile)
    except SQLAlchemyError:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid input data."
        )

    return UserProfileResponseSchema.model_validate(profile)
