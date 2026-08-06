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
    DirectorModel,
    MovieModel,
    movie_directors,
)

from src.database.session_sqlite import get_sqlite_db as get_db
from src.schemas import (
    DirectorCreateResponseSchema,
    DirectorCreateRequestSchema,
    DirectorUpdateRequestSchema,
    DirectorUpdateResponseSchema,
    DirectorListResponseSchema,
    DirectorDetailResponseSchema,
    DirectorItemSchema,
    MovieListItemSchema,
)

settings = get_settings()

router = APIRouter()
oauth2_scheme = HTTPBearer()


@router.post(
    "/",
    status_code=status.HTTP_201_CREATED,
    response_model=DirectorCreateResponseSchema,
    summary="Creates a new director",
    description="Creates a new director in the database.",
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
            "description": "Conflict - Director with this name already exists.",
            "content": {
                "application/json": {
                    "example": {
                        "detail": "Director with the received name already exists."
                    }
                }
            },
        },
        500: {
            "description": "Internal Server Error - An error occurred during director creation.",
            "content": {
                "application/json": {
                    "example": {"detail": "An error occurred during director creation."}
                }
            },
        },
    },
)
async def create_director(
    director_data: DirectorCreateRequestSchema,
    current_user: UserModel = ModeratorOrAdmin,
    db: AsyncSession = Depends(get_db),
) -> DirectorCreateResponseSchema:
    """
    Create a new director.

    Only users with moderator or admin privileges can perform this action.

    Creation a new director.
    If a director with the same name already exists, an HTTP 409 error is returned.
    In case of any unexpected issues during the creation process, an HTTP 500 error is returned.

    Args:
        director_data (DirectorCreateRequestSchema) Contains the director name.
        current_user (UserModel): Authenticated user with required permissions.
        db (AsyncSession): The asynchronous database session.

    Returns:
        DirectorCreateResponseSchema: The newly created director's details.

    Raises:
        HTTPException:
            - 401 Unauthorized if token has expired or invalid or user does not exist.
            - 403 Forbidden - User does not have enough permissions.
            - 409 Conflict if a director with the same name exists.
            - 500 Internal Server Error if an error occurs during director creation.
    """
    stmt = select(DirectorModel).where(DirectorModel.name == director_data.name)
    result = await db.execute(stmt)
    director = result.scalars().one_or_none()
    if director:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Director with the received name already exists.",
        )

    try:
        new_director = DirectorModel(name=director_data.name)
        db.add(new_director)
        await db.commit()
        await db.refresh(new_director)
    except SQLAlchemyError as e:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An error occurred during director creation.",
        ) from e

    return DirectorCreateResponseSchema.model_validate(new_director)


@router.patch(
    "/{director_id}/",
    response_model=DirectorUpdateResponseSchema,
    summary="Updates a director",
    description="Updates an existing director by ID.",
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
            "description": "Not Found - Director with the received ID not found.",
            "content": {
                "application/json": {
                    "example": {"detail": "Director with the received ID not found."}
                }
            },
        },
        409: {
            "description": "Conflict - Director with received name already exists.",
            "content": {
                "application/json": {
                    "example": {"detail": "Director with received name already exists."}
                }
            },
        },
        500: {
            "description": "Internal Server Error - An error occurred during director updating.",
            "content": {
                "application/json": {
                    "example": {"detail": "An error occurred during director updating."}
                }
            },
        },
    },
)
async def update_director(
    director_id: int,
    director_data: DirectorUpdateRequestSchema,
    current_user: UserModel = ModeratorOrAdmin,
    db: AsyncSession = Depends(get_db),
) -> DirectorUpdateResponseSchema:
    """
    Update a director.

    Only users with moderator or admin privileges can perform this action.

    Updating an existing director.
    If a director with the received ID not found, an HTTP 404 error is returned.
    If the director name already exists, a 409 Conflict error is returned.
    In case of any unexpected issues during the updating process, an HTTP 500 error is returned.

    Args:
        director_id (int): The unique identifier of the director.
        director_data (DirectorUpdateRequestSchema): Contains the director name.
        current_user (UserModel): Authenticated user with required permissions.
        db (AsyncSession): The asynchronous database session.

    Returns:
        DirectorUpdateResponseSchema: The updated director's details.

    Raises:
        HTTPException:
            - 401 Unauthorized if token has expired or invalid or user does not exist.
            - 403 Forbidden - User does not have enough permissions.
            - 404 Not found if a director with the received ID not found.
            - 409 Conflict if a director with this name already exists.
            - 500 Internal Server Error if an error occurs during director updating.
    """
    stmt = select(DirectorModel).where(DirectorModel.id == director_id)
    result = await db.execute(stmt)
    director = result.scalars().one_or_none()
    if not director:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Director with the received ID not found.",
        )

    stmt = select(DirectorModel).where(DirectorModel.name == director_data.name)
    result = await db.execute(stmt)
    db_director = result.scalars().one_or_none()

    if db_director and db_director.id != director_id:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Director with the received name already exists.",
        )

    try:
        if director_data.name is not None:
            director.name = director_data.name

        await db.commit()
        await db.refresh(director)
    except SQLAlchemyError as e:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An error occurred during director updating.",
        ) from e

    return DirectorUpdateResponseSchema.model_validate(director)


@router.get(
    "/",
    response_model=DirectorListResponseSchema,
    summary="Get a list of directors with the count of the movies that belong to it",
    description="Returns a list of directors with the count of the movies that belong to it.",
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
async def get_directors_list(
    db: AsyncSession = Depends(get_db),
    current_user: UserModel = AnyAuthenticatedUser,
) -> DirectorListResponseSchema:
    """
    Endpoint for retrieving a list of directors with the count of the movies that belong to it.

    Only authenticated users can perform this action.

    Returns a list of directors with the count of the movies that belong to it.
    If no directors exist, an empty list is returned.

    Args:
        db (AsyncSession): The asynchronous database session.
        current_user (UserModel): Authenticated user with required permissions.


    Returns:
        DirectorListResponseSchema: a list of directors with the count of the movies or empty list
        if no directors exist.

    Raises:
        HTTPException:
            - 401 Unauthorized if token has expired or invalid or user does not exist.
            - 403 Forbidden - User does not have enough permissions.
    """
    stmt = (
        select(
            DirectorModel.id,
            DirectorModel.name,
            func.count(MovieModel.id).label("movies_count"),
        )
        .select_from(DirectorModel)
        .outerjoin(movie_directors, DirectorModel.id == movie_directors.c.director_id)
        .outerjoin(MovieModel, MovieModel.id == movie_directors.c.movie_id)
        .group_by(DirectorModel.id)
    )

    result = await db.execute(stmt)
    rows = result.all()

    response = [
        DirectorItemSchema(id=row.id, name=row.name, movies_count=row.movies_count)
        for row in rows
    ]

    return DirectorListResponseSchema(directors=response)


@router.get(
    "/{director_id}/",
    response_model=DirectorDetailResponseSchema,
    summary="Get director details by ID with a list of their movies",
    description="Returns detailed information about a director and the list of movies directed by them.",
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
            "description": "Not Found - Director with the given ID was not found.",
            "content": {
                "application/json": {
                    "example": {"detail": "Director with the given ID was not found."}
                }
            },
        },
    },
)
async def get_director_by_id(
    director_id: int,
    current_user: UserModel = AnyAuthenticatedUser,
    db: AsyncSession = Depends(get_db),
) -> DirectorDetailResponseSchema:
    """
    Returns detailed information about a director and the list of movies directed by them.

    Only authenticated users can perform this action.

    Args:
        director_id (int) The unique identifier of the director.
        current_user (UserModel): Authenticated user with required permissions.
        db (AsyncSession): The asynchronous database session.

    Return:
        DirectorDetailResponseSchema: response detailed information about a director by ID,
        with a list of movies that belong to it.

    Raises:
        HTTPException:
            - 401 Unauthorized if token has expired or invalid or user does not exist.
            - 403 Forbidden - User does not have enough permissions.
            - 404 Not Found - Director with the given ID was not found.
    """
    stmt = select(DirectorModel).where(DirectorModel.id == director_id)
    result = await db.execute(stmt)
    db_director = result.scalars().first()

    if not db_director:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Director with the given ID was not found.",
        )

    stmt = (
        select(MovieModel)
        .options(
            selectinload(MovieModel.stars),
            selectinload(MovieModel.directors),
            selectinload(MovieModel.genres),
        )
        .where(MovieModel.directors.any(DirectorModel.id == director_id))
    )

    movies = (await db.execute(stmt)).scalars().unique().all()
    movie_list = [MovieListItemSchema.model_validate(movie) for movie in movies]
    response = DirectorDetailResponseSchema(
        director_id=db_director.id, director_name=db_director.name, movies=movie_list
    )

    return response


@router.delete(
    "/{director_id}/",
    summary="Delete a director by ID",
    description=(
        "Delete a director from the database by ID. "
        "If the director exists, it will be deleted."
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
            "description": "Not Found - Director with the received id not found.",
            "content": {
                "application/json": {
                    "example": {"detail": "Director with the given ID was not found."}
                }
            },
        },
    },
    status_code=204,
)
async def delete_director_by_id(
    director_id: int,
    current_user: UserModel = ModeratorOrAdmin,
    db: AsyncSession = Depends(get_db),
) -> None:
    """
    Delete a director by ID.

    Only users with moderator or admin privileges can perform this action.

    This function deletes a director by ID.
    If the director does not exist, a 404 error is raised.

    Args:
        director_id (int) The unique identifier of the director.
        current_user (UserModel): Authenticated user with required permissions.
        db (AsyncSession): The asynchronous database session.

    Raises:
        HTTPException:
            - 401 Unauthorized if token has expired or invalid or user does not exist.
            - 403 Forbidden - User does not have enough permissions.
            - 404 Not found if a director with the received ID not found.
    """
    stmt = select(DirectorModel).where(DirectorModel.id == director_id)
    result = await db.execute(stmt)
    director = result.scalars().one_or_none()
    if not director:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Director with the given ID was not found.",
        )

    await db.delete(director)
    await db.commit()