from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession
from starlette import status

from src.models.movies import GenreModel, StarModel

from src.database.session_sqlite import get_sqlite_db as get_db
from src.schemas import (
    GenreCreateRequestSchema,
    GenreCreateResponseSchema,
    GenreUpdateRequestSchema,
    GenreUpdateResponseSchema,
    GenreListResponseSchema,
    GenreDetailSchema,
    StarCreateRequestSchema,
    StarCreateResponseSchema,
    StarUpdateRequestSchema,
    StarUpdateResponseSchema,
    StarListResponseSchema,
    StarDetailSchema,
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


@router.post(
    "/stars/",
    response_model=StarCreateResponseSchema,
    summary="Creates a new star.",
    description="Creates a new star in the database.",
    status_code=status.HTTP_201_CREATED,
    responses={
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
    star: StarCreateRequestSchema, db: AsyncSession = Depends(get_db)
):
    """
    Endpoint for star creation.

    Creation a new star.
    If a star with the same name already exists, an HTTP 409 error is returned.
    In case of any unexpected issues during the creation process, an HTTP 500 error is returned.

    Args:
        star (StarCreateRequestSchema) Contains the star name.
        db (AsyncSession): The asynchronous database session.

    Returns:
        StarCreateResponseSchema: The newly created star's details.

    Raises:
        HTTPException:
            - 409 Conflict if a star with the same name exists.
            - 500 Internal Server Error if an error occurs during star creation.
    """
    stmt = select(StarModel).where(StarModel.name == star.name)
    result = await db.execute(stmt)
    db_star = result.scalars().one_or_none()
    if db_star:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Star with name {star.name} already exists.",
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

    return new_star


@router.patch(
    "/stars/{star_id}/",
    response_model=StarUpdateResponseSchema,
    summary="Updates star.",
    description="Updates an existing star by ID.",
    responses={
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
    star_id: int, star: StarUpdateRequestSchema, db: AsyncSession = Depends(get_db)
):
    """
    Endpoint for star updating.

    Updating an existing star.
    If a star with the received ID not found, an HTTP 404 error is returned.
    If the star name already exists, a 409 Conflict error is returned.
    In case of any unexpected issues during the updating process, an HTTP 500 error is returned.

    Args:
        star_id (int) Star ID.
        star (StarUpdateRequestSchema) Contains the star name.
        db (AsyncSession): The asynchronous database session.

    Returns:
        StarUpdateResponseSchema: The updated star's details.

    Raises:
        HTTPException:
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
            detail=f"Star with id {star_id} not found.",
        )

    stmt = select(StarModel).where(StarModel.name == star.name)
    result = await db.execute(stmt)
    existing_star_name = result.scalars().one_or_none()
    if existing_star_name and existing_star_name.id != star_id:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Star with name {star.name} already exists.",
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

    return db_star


@router.get(
    "/stars/",
    response_model=StarListResponseSchema,
    summary="Get a list of stars.",
    description="Returns a list of stars.",
)
async def get_stars_list(db: AsyncSession = Depends(get_db)):
    """
    Endpoint for retrieving a list of stars.

    Returns a list of stars. If no stars exist, an empty list is returned.

    Args:
        db (AsyncSession): The asynchronous database session.

    Returns:
        StarListResponseSchema: A list of stars or empty list if no stars exist.
    """
    stmt = select(StarModel)
    result = await db.execute(stmt)
    db_stars = result.scalars().all()

    return StarListResponseSchema(stars=list(db_stars))


@router.get(
    "/stars/{star_id}",
    response_model=StarDetailSchema,
    summary="Get a star.",
    description="Get a star by ID.",
    responses={
        404: {
            "description": "Not Found - Star with the received id not found.",
            "content": {
                "application/json": {
                    "example": {"detail": "Star with id 17 not found."}
                }
            },
        }
    },
)
async def get_star_by_id(star_id: int, db: AsyncSession = Depends(get_db)):
    """
    Endpoint for retrieving a star by ID.

    Returns a detail information of star.

    Args:
        star_id (int) Star ID.
        db (AsyncSession): The asynchronous database session.

    Returns:
        StarDetailSchema: A detail information of star.

    Raises:
        HTTPException:
            - 404 Not found if a star with the received ID not found.
    """
    stmt = select(StarModel).where(StarModel.id == star_id)
    result = await db.execute(stmt)
    db_star = result.scalars().one_or_none()
    if not db_star:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Star with id {star_id} not found.",
        )

    return db_star


@router.delete(
    "/stars/{star_id}/",
    summary="Delete a star by ID",
    description=(
        "Delete a star from the database by ID. "
        "If the star exists, it will be deleted."
    ),
    responses={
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
async def delete_star_by_id(star_id: int, db: AsyncSession = Depends(get_db)):
    """
    Delete a star by ID.

    This function deletes a star by ID.
    If the star does not exist, a 404 error is raised.

    Args:
        star_id (int) Star ID.
        db (AsyncSession): The asynchronous database session.

    Raises:
        HTTPException:
            - 404 Not found if a star with the received ID not found.
    """
    stmt = select(StarModel).where(StarModel.id == star_id)
    result = await db.execute(stmt)
    db_star = result.scalars().one_or_none()
    if not db_star:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Star with id {star_id} not found.",
        )

    await db.delete(db_star)
    await db.commit()
