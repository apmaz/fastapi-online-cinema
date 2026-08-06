from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import HTTPBearer
from sqlalchemy import select, func
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload
from starlette import status

from src.config import get_settings
from src.security.permissions import ModeratorOrAdmin, AnyAuthenticatedUser
from src.models import (
    UserModel,
    StarModel,
    MovieModel,
    movie_stars,
)

from src.database.session_sqlite import get_sqlite_db as get_db
from src.schemas import (
    StarCreateRequestSchema,
    StarCreateResponseSchema,
    StarUpdateRequestSchema,
    StarUpdateResponseSchema,
    StarListResponseSchema,
    StarDetailResponseSchema,
    StarItemSchema,
    MovieListItemSchema,
)

settings = get_settings()

router = APIRouter()
oauth2_scheme = HTTPBearer()


@router.post(
    "/",
    status_code=status.HTTP_201_CREATED,
    response_model=StarCreateResponseSchema,
    summary="Creates a new star",
    description="Creates a new star in the database.",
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
        409: {
            "description": "Conflict - Star with this name already exists.",
            "content": {
                "application/json": {
                    "example": {"detail": "Star with name Alex Pit already exists."}
                }
            },
        },
        500: {
            "description": "Internal Server Error - An error occurred during star creation.",
            "content": {
                "application/json": {
                    "example": {"detail": "An error occurred during star creation."}
                }
            },
        },
    },
)
async def create_star(
    star: StarCreateRequestSchema,
    current_user: UserModel = ModeratorOrAdmin,
    db: AsyncSession = Depends(get_db),
) -> StarCreateResponseSchema:
    """
    Create a new star.

    Only users with moderator or admin privileges can perform this action.

    Creation a new star.
    If a star with the same name already exists, an HTTP 409 error is returned.
    In case of any unexpected issues during the creation process, an HTTP 500 error is returned.

    Args:
        star (StarCreateRequestSchema) Contains the star name.
        current_user (UserModel): Authenticated user with required permissions.
        db (AsyncSession): The asynchronous database session.

    Returns:
        StarCreateResponseSchema: The newly created star's details.

    Raises:
        HTTPException:
            - 401 Unauthorized if token has expired or invalid or user does not exist.
            - 403 Forbidden - User does not have enough permissions.
            - 409 Conflict if a star with the same name exists.
            - 500 Internal Server Error if an error occurs during star creation.
    """
    stmt = select(StarModel).where(StarModel.name == star.name)
    result = await db.execute(stmt)
    db_star = result.scalars().one_or_none()
    if db_star:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Star with the received name already exists.",
        )

    try:
        new_star = StarModel(name=star.name)
        db.add(new_star)
        await db.commit()
        await db.refresh(new_star)
    except SQLAlchemyError as e:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An error occurred during star creation.",
        ) from e

    return StarCreateResponseSchema.model_validate(new_star)


@router.patch(
    "/{star_id}/",
    response_model=StarUpdateResponseSchema,
    summary="Updates a star",
    description="Updates an existing star by ID.",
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
            "description": "Not Found - Star with the received id not found.",
            "content": {
                "application/json": {
                    "example": {"detail": "Star with id 17 not found."}
                }
            },
        },
        409: {
            "description": "Conflict - Star with received name already exists.",
            "content": {
                "application/json": {
                    "example": {"detail": "Star with name Alex Pit already exists."}
                }
            },
        },
        500: {
            "description": "Internal Server Error - An error occurred during star updating.",
            "content": {
                "application/json": {
                    "example": {"detail": "An error occurred during star updating."}
                }
            },
        },
    },
)
async def update_star(
    star_id: int,
    star: StarUpdateRequestSchema,
    current_user: UserModel = ModeratorOrAdmin,
    db: AsyncSession = Depends(get_db),
) -> StarUpdateResponseSchema:
    """
    Update a star.

    Only users with moderator or admin privileges can perform this action.

    Updating an existing star.
    If a star with the received ID not found, an HTTP 404 error is returned.
    If the star name already exists, a 409 Conflict error is returned.
    In case of any unexpected issues during the updating process, an HTTP 500 error is returned.

    Args:
        star_id (int) Star ID.
        star (StarUpdateRequestSchema) Contains the star name.
        current_user (UserModel): Authenticated user with required permissions.
        db (AsyncSession): The asynchronous database session.

    Returns:
        StarUpdateResponseSchema: The updated star's details.

    Raises:
        HTTPException:
            - 401 Unauthorized if token has expired or invalid or user does not exist.
            - 403 Forbidden - User does not have enough permissions.
            - 404 Not found If a star with the received ID not found.
            - 409 Conflict Star with this name already exists.
            - 500 Internal Server Error if an error occurs during star updating.
    """
    stmt = select(StarModel).where(StarModel.id == star_id)
    result = await db.execute(stmt)
    db_star = result.scalars().one_or_none()
    if not db_star:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Star with the received ID not found.",
        )

    stmt = select(StarModel).where(StarModel.name == star.name)
    result = await db.execute(stmt)
    existing_star_name = result.scalars().one_or_none()
    if existing_star_name and existing_star_name.id != star_id:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Star with the received name already exists.",
        )

    try:
        if star.name is not None:
            db_star.name = star.name

        await db.commit()
        await db.refresh(db_star)
    except SQLAlchemyError as e:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An error occurred during star updating.",
        ) from e

    return StarUpdateResponseSchema.model_validate(db_star)


@router.get(
    "/",
    response_model=StarListResponseSchema,
    summary="Get a list of stars with the count of the movies that belong to it",
    description="Returns a list of stars with the count of the movies that belong to it.",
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
async def get_stars_list(
    db: AsyncSession = Depends(get_db),
    current_user: UserModel = AnyAuthenticatedUser,
) -> StarListResponseSchema:
    """
    Endpoint for retrieving a list of stars with the count of the movies that belong to it.

    Only authenticated users can perform this action.

    Returns a list of stars with the count of the movies that belong to it.
    If no stars exist, an empty list is returned.

    Args:
        db (AsyncSession): The asynchronous database session.
        current_user (UserModel): Authenticated user with required permissions.

    Returns:
        StarListResponseSchema: a list of stars with the count of the movies or empty list
        if no stars exist.

    Raises:
        HTTPException:
            - 401 Unauthorized if token has expired or invalid or user does not exist.
            - 403 Forbidden - User does not have enough permissions.
    """
    stmt = (
        select(
            StarModel.id,
            StarModel.name,
            func.count(MovieModel.id).label("movies_count"),
        )
        .select_from(StarModel)
        .outerjoin(movie_stars, StarModel.id == movie_stars.c.star_id)
        .outerjoin(MovieModel, MovieModel.id == movie_stars.c.movie_id)
        .group_by(StarModel.id)
    )

    result = await db.execute(stmt)
    rows = result.all()

    response = [
        StarItemSchema(id=row.id, name=row.name, movies_count=row.movies_count)
        for row in rows
    ]

    return StarListResponseSchema(stars=response)


@router.get(
    "/{star_id}/",
    response_model=StarDetailResponseSchema,
    summary="Get star details by ID with a list of their movies",
    description="Returns detailed information about a star and the list of movies they appeared in.",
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
            "description": "Not Found - Star with the given ID was not found.",
            "content": {
                "application/json": {
                    "example": {"detail": "Star with the given ID was not found."}
                }
            },
        },
    },
)
async def get_star_by_id(
    star_id: int,
    current_user: UserModel = AnyAuthenticatedUser,
    db: AsyncSession = Depends(get_db),
) -> StarDetailResponseSchema:
    """
    Returns detailed information about a star and the list of movies they appeared in.

    Only authenticated users can perform this action.

    Args:
        star_id (int) The unique identifier of the star.
        current_user (UserModel): Authenticated user with required permissions.
        db (AsyncSession): The asynchronous database session.

    Return:
        StarDetailResponseSchema: response detailed information about a star by ID,
        with a paginated list of movies that belong to it.

    Raises:
        HTTPException:
            - 401 Unauthorized if token has expired or invalid or user does not exist.
            - 403 Forbidden - User does not have enough permissions.
            - 404 Not Found - Star with the given ID was not found.
    """
    stmt = select(StarModel).where(StarModel.id == star_id)
    result = await db.execute(stmt)
    star = result.scalars().first()

    if not star:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Star with the given ID was not found.",
        )

    stmt = (
        select(MovieModel)
        .options(
            selectinload(MovieModel.stars),
            selectinload(MovieModel.directors),
            selectinload(MovieModel.genres),
        )
        .where(MovieModel.stars.any(StarModel.id == star_id))
    )

    movies = (await db.execute(stmt)).scalars().unique().all()

    movie_list = [MovieListItemSchema.model_validate(movie) for movie in movies]
    response = StarDetailResponseSchema(
        star_id=star.id,
        star_name=star.name,
        movies=movie_list,
    )

    return response


@router.delete(
    "/{star_id}/",
    summary="Delete a star by ID",
    description=(
        "Delete a star from the database by ID. "
        "If the star exists, it will be deleted."
    ),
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
            "description": "Not Found - Star with the received id not found.",
            "content": {
                "application/json": {
                    "example": {"detail": "Star with id 17 not found."}
                }
            },
        },
    },
    status_code=204,
)
async def delete_star_by_id(
    star_id: int,
    current_user: UserModel = ModeratorOrAdmin,
    db: AsyncSession = Depends(get_db),
) -> None:
    """
    Delete a star by ID.

    Only users with moderator or admin privileges can perform this action.

    This function deletes a star by ID.
    If the star does not exist, a 404 error is raised.

    Args:
        star_id (int) Star ID.
        current_user (UserModel): Authenticated user with required permissions.
        db (AsyncSession): The asynchronous database session.

    Raises:
        HTTPException:
            - 401 Unauthorized if token has expired or invalid or user does not exist.
            - 403 Forbidden - User does not have enough permissions.
            - 404 Not found if a star with the received ID not found.
    """
    stmt = select(StarModel).where(StarModel.id == star_id)
    result = await db.execute(stmt)
    db_star = result.scalars().one_or_none()
    if not db_star:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Star with the given ID was not found.",
        )

    await db.delete(db_star)
    await db.commit()
