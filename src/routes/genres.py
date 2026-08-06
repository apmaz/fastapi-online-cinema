from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select, func
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload
from starlette import status

from src.config import get_settings
from src.security.permissions import ModeratorOrAdmin, AnyAuthenticatedUser
from src.models import (
    UserModel,
    GenreModel,
    MovieModel,
    movie_genres,
)

from src.database.session_sqlite import get_sqlite_db as get_db
from src.schemas import (
    GenreCreateRequestSchema,
    GenreCreateResponseSchema,
    GenreUpdateRequestSchema,
    GenreUpdateResponseSchema,
    GenreListResponseSchema,
    GenreDetailResponseSchema,
    GenreItemSchema,
    MovieListItemSchema,
)

settings = get_settings()

router = APIRouter()


@router.post(
    "/",
    response_model=GenreCreateResponseSchema,
    status_code=201,
    summary="Creates a new genre",
    description="Creates a new genre in the database.",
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
            "description": "Conflict - Genre with this name already exists.",
            "content": {
                "application/json": {
                    "example": {"detail": "Genre with name Comedy already exists."}
                }
            },
        },
        500: {
            "description": "Internal Server Error - An error occurred during genre creation.",
            "content": {
                "application/json": {
                    "example": {"detail": "An error occurred during genre creation."}
                }
            },
        },
    },
)
async def create_genre(
    genre: GenreCreateRequestSchema,
    current_user: UserModel = ModeratorOrAdmin,
    db: AsyncSession = Depends(get_db),
) -> GenreCreateResponseSchema:
    """
    Create a new genre.

    Only users with moderator or admin privileges can perform this action.

    If a genre with the same name already exists, an HTTP 409 error is returned.
    In case of any unexpected issues during the creation process, an HTTP 500 error is returned.

    Args:
        genre (GenreCreateRequestSchema) Contains the genre name.
        current_user (UserModel): Authenticated user with required permissions.
        db (AsyncSession): The asynchronous database session.

    Returns:
        GenreCreateResponseSchema: The newly created genre's details.

    Raises:
        HTTPException:
            - 401 Unauthorized if token has expired or invalid or user does not exist.
            - 403 Forbidden - User does not have enough permissions.
            - 409 Conflict if a genre with the same name exists.
            - 500 Internal Server Error if an error occurs during genre creation.
    """
    stmt = select(GenreModel).where(GenreModel.name == genre.name)
    result = await db.execute(stmt)
    db_genre = result.scalars().one_or_none()
    if db_genre:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Genre with the received name already exists.",
        )

    try:
        new_genre = GenreModel(name=genre.name)
        db.add(new_genre)
        await db.commit()
        await db.refresh(new_genre)
    except SQLAlchemyError as e:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An error occurred during genre creation.",
        ) from e

    return GenreCreateResponseSchema.model_validate(new_genre)


@router.patch(
    "/{genre_id}/",
    response_model=GenreUpdateResponseSchema,
    summary="Updates genre",
    description="Updates an existing genre by ID.",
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
            "description": "Not Found - Genre with the received id not found.",
            "content": {
                "application/json": {
                    "example": {"detail": "Genre with id 17 not found."}
                }
            },
        },
        409: {
            "description": "Conflict - Genre with received name already exists.",
            "content": {
                "application/json": {
                    "example": {"detail": "Genre with name Comedy already exists."}
                }
            },
        },
        500: {
            "description": "Internal Server Error - An error occurred during genre updating.",
            "content": {
                "application/json": {
                    "example": {"detail": "An error occurred during genre updating."}
                }
            },
        },
    },
)
async def update_genre(
    genre_id: int,
    genre: GenreUpdateRequestSchema,
    current_user: UserModel = ModeratorOrAdmin,
    db: AsyncSession = Depends(get_db),
) -> GenreUpdateResponseSchema:
    """
    Update a genre.

    Only users with moderator or admin privileges can perform this action.

    Updating an existing genre.
    If a genre with the received ID not found, an HTTP 404 error is returned.
    If the genre name already exists, a 409 Conflict error is returned.
    In case of any unexpected issues during the updating process, an HTTP 500 error is returned.

    Args:
        genre_id (int) Genre ID.
        genre (GenreUpdateRequestSchema) Contains the genre name.
        current_user (UserModel): Authenticated user with required permissions.
        db (AsyncSession): The asynchronous database session.

    Returns:
        GenreUpdateResponseSchema: The updated genre's details.

    Raises:
        HTTPException:
            - 401 Unauthorized if token has expired or invalid or user does not exist.
            - 403 Forbidden - User does not have enough permissions.
            - 404 Not found if a genre with the received ID not found.
            - 409 Conflict Genre with this name already exists.
            - 500 Internal Server Error if an error occurs during genre updating.
    """
    stmt = select(GenreModel).where(GenreModel.id == genre_id)
    result = await db.execute(stmt)
    db_genre = result.scalars().one_or_none()
    if not db_genre:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Genre with the received ID not found.",
        )

    stmt = select(GenreModel).where(GenreModel.name == genre.name)
    result = await db.execute(stmt)
    existing_genre_name = result.scalars().one_or_none()
    if existing_genre_name and existing_genre_name.id != genre_id:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Genre with the received name already exists.",
        )

    try:
        if genre.name is not None:
            db_genre.name = genre.name

        await db.commit()
        await db.refresh(db_genre)
    except SQLAlchemyError as e:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An error occurred during genre updating.",
        ) from e

    return GenreUpdateResponseSchema.model_validate(db_genre)


@router.get(
    "/",
    response_model=GenreListResponseSchema,
    summary="Get a list of genres with the count of the movies that belong to it",
    description="Returns a list of genres with the count of the movies that belong to it.",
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
async def get_genre_list(
    db: AsyncSession = Depends(get_db),
    current_user: UserModel = AnyAuthenticatedUser,
) -> GenreListResponseSchema:
    """
    Endpoint for retrieving a list of genres with the count of the movies that belong to it.

    Only authenticated users can perform this action.

    Returns a list of genres with the count of the movies that belong to it.
    If no genres exist, an empty list is returned.

    Args:
        db (AsyncSession): The asynchronous database session.
        current_user (UserModel): Authenticated user with required permissions.

    Returns:
        GenreListResponseSchema: a list of genres with the count of the movies or empty list
        if no genres exist.

    Raises:
        HTTPException:
            - 401 Unauthorized if token has expired or invalid or user does not exist.
            - 403 Forbidden - User does not have enough permissions.
    """
    stmt = (
        select(
            GenreModel.id,
            GenreModel.name,
            func.count(MovieModel.id).label("movies_count"),
        )
        .select_from(GenreModel)
        .outerjoin(movie_genres, GenreModel.id == movie_genres.c.genre_id)
        .outerjoin(MovieModel, MovieModel.id == movie_genres.c.movie_id)
        .group_by(GenreModel.id)
    )

    result = await db.execute(stmt)
    rows = result.all()

    response = [
        GenreItemSchema(id=row.id, name=row.name, movies_count=row.movies_count)
        for row in rows
    ]

    return GenreListResponseSchema(genres=response)


@router.get(
    "/{genre_id}/",
    response_model=GenreDetailResponseSchema,
    summary="Get genre details by ID with a list of their movies",
    description="Returns detailed information about a genre and the list of movies in that genre.",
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
            "description": "Not Found - Genre with the given ID was not found.",
            "content": {
                "application/json": {
                    "example": {"detail": "Genre with the given ID was not found."}
                }
            },
        },
    },
)
async def get_genre_by_id(
    genre_id: int,
    current_user: UserModel = AnyAuthenticatedUser,
    db: AsyncSession = Depends(get_db),
) -> GenreDetailResponseSchema:
    """
    Returns detailed information about a genre and the list of movies in that genre.

    Only authenticated users can perform this action.

    Args:
        genre_id (int) The unique identifier of the genre.
        current_user (UserModel): Authenticated user with required permissions.
        db (AsyncSession): The asynchronous database session.

    Return:
        GenreDetailResponseSchema: response detailed information about a genre by ID,
        with a paginated list of movies that belong to it.

    Raises:
        HTTPException:
            - 401 Unauthorized if token has expired or invalid or user does not exist.
            - 403 Forbidden - User does not have enough permissions.
            - 404 Not Found - Genre with the given ID was not found.
    """
    stmt = select(GenreModel).where(GenreModel.id == genre_id)
    result = await db.execute(stmt)
    genre = result.scalars().first()

    if not genre:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Genre with the given ID was not found.",
        )

    stmt = (
        select(MovieModel)
        .options(
            selectinload(MovieModel.stars),
            selectinload(MovieModel.directors),
            selectinload(MovieModel.genres),
        )
        .where(MovieModel.genres.any(GenreModel.id == genre_id))
    )

    movies = (await db.execute(stmt)).scalars().unique().all()
    movie_list = [MovieListItemSchema.model_validate(movie) for movie in movies]
    response = GenreDetailResponseSchema(
        genre_id=genre.id,
        genre_name=genre.name,
        movies=movie_list,
    )

    return response


@router.delete(
    "/{genre_id}/",
    summary="Delete a genre by ID",
    description=(
        "Delete a genre from the database by ID. "
        "If the genre exists, it will be deleted."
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
            "description": "Not Found - Genre with the received id not found.",
            "content": {
                "application/json": {
                    "example": {"detail": "Genre with id 17 not found."}
                }
            },
        },
    },
    status_code=204,
)
async def delete_genre_by_id(
    genre_id: int,
    current_user: UserModel = ModeratorOrAdmin,
    db: AsyncSession = Depends(get_db),
) -> None:
    """
    Delete a genre by ID.

    Only users with moderator or admin privileges can perform this action.

    This function deletes a genre by ID.
    If the genre does not exist, a 404 error is raised.

    Args:
        genre_id (int) Genre ID.
        current_user (UserModel): Authenticated user with required permissions.
        db (AsyncSession): The asynchronous database session.

    Raises:
        HTTPException:
            - 401 Unauthorized if token has expired or invalid or user does not exist.
            - 403 Forbidden - User does not have enough permissions.
            - 404 Not found if a genre with the received ID not found.
    """
    stmt = select(GenreModel).where(GenreModel.id == genre_id)
    result = await db.execute(stmt)
    db_genre = result.scalars().one_or_none()
    if not db_genre:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Genre with the given ID was not found.",
        )

    await db.delete(db_genre)
    await db.commit()
