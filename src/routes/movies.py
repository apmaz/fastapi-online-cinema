from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession
from starlette import status

from src.models.movies import GenreModel

from src.database.session_sqlite import get_sqlite_db as get_db
from src.schemas import (
    GenreCreateRequestSchema,
    GenreCreateResponseSchema,
    GenreUpdateRequestSchema,
    GenreUpdateResponseSchema,
    GenreListResponseSchema,
    GenreDetailSchema,
)

router = APIRouter()


@router.post(
    "/genres/",
    response_model=GenreCreateResponseSchema,
    summary="Creates a new genre.",
    description="Creates a new genre in the database.",
    status_code=status.HTTP_201_CREATED,
    responses={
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
    genre: GenreCreateRequestSchema, db: AsyncSession = Depends(get_db)
):
    """
    Endpoint for genre creation.

    Creation a new genre.
    If a genre with the same name already exists, an HTTP 409 error is returned.
    In case of any unexpected issues during the creation process, an HTTP 500 error is returned.

    Args:
        genre (GenreCreateRequestSchema) Contains the genre name.
        db (AsyncSession): The asynchronous database session.

    Returns:
        GenreCreateResponseSchema: The newly created genre's details.

    Raises:
        HTTPException:
            - 409 Conflict if a genre with the same name exists.
            - 500 Internal Server Error if an error occurs during genre creation.
    """
    stmt = select(GenreModel).where(GenreModel.name == genre.name)
    result = await db.execute(stmt)
    db_genre = result.scalars().one_or_none()
    if db_genre:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Genre with name {genre.name} already exists.",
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

    return new_genre


@router.patch(
    "/genres/{genre_id}/",
    response_model=GenreUpdateResponseSchema,
    summary="Updates genre.",
    description="Updates an existing genre by ID.",
    responses={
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
    genre_id: int, genre: GenreUpdateRequestSchema, db: AsyncSession = Depends(get_db)
):
    """
    Endpoint for genre updating.

    Updating an existing genre.
    If a genre with the received ID not found, an HTTP 404 error is returned.
    If the genre name already exists, a 409 Conflict error is returned.
    In case of any unexpected issues during the updating process, an HTTP 500 error is returned.

    Args:
        genre_id (int) Genre ID.
        genre (GenreUpdateRequestSchema) Contains the genre name.
        db (AsyncSession): The asynchronous database session.

    Returns:
        GenreUpdateResponseSchema: The updated genre's details.

    Raises:
        HTTPException:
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
            detail=f"Genre with id {genre_id} not found.",
        )

    stmt = select(GenreModel).where(GenreModel.name == genre.name)
    result = await db.execute(stmt)
    existing_genre_name = result.scalars().one_or_none()
    if existing_genre_name and existing_genre_name.id != genre_id:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Genre with name {genre.name} already exists.",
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

    return db_genre


@router.get(
    "/genres/",
    response_model=GenreListResponseSchema,
    summary="Get a list of genres.",
    description="Returns a list of genres.",
)
async def get_genre_list(db: AsyncSession = Depends(get_db)):
    """
    Endpoint for retrieving a list of genres.

    Returns a list of genres. If no genres exist, an empty list is returned.

    Args:
        db (AsyncSession): The asynchronous database session.

    Returns:
        GenreListResponseSchema: A list of genres or empty list if no genres exist.
    """
    stmt = select(GenreModel)
    result = await db.execute(stmt)
    db_genres = result.scalars().all()

    return GenreListResponseSchema(genres=list(db_genres))


@router.get(
    "/genres/{genre_id}",
    response_model=GenreDetailSchema,
    summary="Get a genre.",
    description="Get a genre by ID.",
    responses={
        404: {
            "description": "Not Found - Genre with the received id not found.",
            "content": {
                "application/json": {
                    "example": {"detail": "Genre with id 17 not found."}
                }
            },
        }
    },
)
async def get_genre_by_id(genre_id: int, db: AsyncSession = Depends(get_db)):
    """
    Endpoint for retrieving a genre by ID.

    Returns a detail information of genre.

    Args:
        genre_id (int) Genre ID.
        db (AsyncSession): The asynchronous database session.

    Returns:
        GenreDetailSchema: A detail information of genre.

    Raises:
        HTTPException:
            - 404 Not found if a genre with the received ID not found.
    """
    stmt = select(GenreModel).where(GenreModel.id == genre_id)
    result = await db.execute(stmt)
    db_genre = result.scalars().one_or_none()
    if not db_genre:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Genre with id {genre_id} not found.",
        )

    return db_genre


@router.delete(
    "/genres/{genre_id}/",
    summary="Delete a genre by ID",
    description=(
        "Delete a genre from the database by ID. "
        "If the genre exists, it will be deleted."
    ),
    responses={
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
async def delete_genre_by_id(genre_id: int, db: AsyncSession = Depends(get_db)):
    """
    Delete a genre by ID.

    This function deletes a genre by ID.
    If the genre does not exist, a 404 error is raised.

    Args:
        genre_id (int) Genre ID.
        db (AsyncSession): The asynchronous database session.

    Raises:
        HTTPException:
            - 404 Not found if a genre with the received ID not found.
    """
    stmt = select(GenreModel).where(GenreModel.id == genre_id)
    result = await db.execute(stmt)
    db_genre = result.scalars().one_or_none()
    if not db_genre:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Genre with id {genre_id} not found.",
        )

    await db.delete(db_genre)
    await db.commit()
