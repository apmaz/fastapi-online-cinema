from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import HTTPBearer
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession
from starlette import status

from src.config import get_settings
from src.security.permissions import AnyAuthenticatedUser
from src.models import (
    UserModel,
    MovieModel,
    RatingMovieModel,
)

from src.database.session_sqlite import get_sqlite_db as get_db
from src.schemas import (
    RatingCreateRequestSchema,
    RatingCreateResponseSchema,
    RatingUpdateRequestSchema,
    RatingUpdateResponseSchema,
)

settings = get_settings()

router = APIRouter()
oauth2_scheme = HTTPBearer()


@router.post(
    "/movies/{movie_id}/rating/",
    response_model=RatingCreateResponseSchema,
    summary="Create a rating for a movie",
    description="Create a rating for a movie on a 10-point scale",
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
        403: {
            "description": "Forbidden - User does not have enough permissions.",
            "content": {
                "application/json": {"example": {"detail": "Not enough permissions"}}
            },
        },
        404: {
            "description": "Movie not found.",
            "content": {
                "application/json": {
                    "example": {"detail": "Movie with the given ID was not found."}
                }
            },
        },
        409: {
            "description": "Rating from current user already exists",
            "content": {
                "application/json": {
                    "example": {"detail": "You have already rated this movie."}
                }
            },
        },
        500: {
            "description": "Internal Server Error - An error occurred while processing the request.",
            "content": {
                "application/json": {
                    "example": {
                        "detail": "An error occurred while creating the rating."
                    }
                }
            },
        },
    },
)
async def create_movie_rating(
    movie_id: int,
    rating_data: RatingCreateRequestSchema,
    current_user: UserModel = AnyAuthenticatedUser,
    db: AsyncSession = Depends(get_db),
) -> RatingCreateResponseSchema:
    """
    Create a rating for a movie.

    Only authenticated users can perform this action.

    Creates a rating for a movie on a 10-point scale.
    If a rating from the current user already exists, a 409 error is raised.

    Args:
        movie_id (int): The unique identifier of the movie.
        rating_data (RatingCreateRequestSchema): The rating value.
        current_user (UserModel): Authenticated user with required permissions.
        db (AsyncSession): The asynchronous database session.

    Returns:
        RatingCreateResponseSchema: The created rating.

    Raises:
        HTTPException:
            - 401 Unauthorized: If the token is expired, invalid, or the user does not exist.
            - 403 Forbidden - User does not have enough permissions.
            - 404 Not Found: If the movie with the given ID is not found.
            - 409 Conflict: If a rating from the current user already exists.
            - 500 Internal Server Error: If an error occurs while creating the rating.
    """
    stmt = select(MovieModel).where(MovieModel.id == movie_id)
    result = await db.execute(stmt)
    movie = result.scalar_one_or_none()

    if movie is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Movie with the given ID was not found.",
        )

    stmt = select(RatingMovieModel).where(
        RatingMovieModel.user_id == current_user.id,
        RatingMovieModel.movie_id == movie_id,
    )
    result = await db.execute(stmt)
    rating = result.scalar_one_or_none()

    if rating:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="You have already rated this movie",
        )

    try:
        new_rating = RatingMovieModel(
            user_id=current_user.id, movie_id=movie_id, rating=rating_data.rating
        )
        db.add(new_rating)
        await db.commit()
        await db.refresh(new_rating)
    except SQLAlchemyError as e:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An error occurred during rating creating.",
        ) from e

    return RatingCreateResponseSchema.model_validate(new_rating)


@router.patch(
    "/movies/{movie_id}/rating/",
    response_model=RatingUpdateResponseSchema,
    summary="Update a rating for a movie by ID",
    description="Update a rating for a movie by ID on a 10-point scale",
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
            "description": "Movie or rating was not found.",
            "content": {
                "application/json": {
                    "examples": {
                        "movie_not_found": {
                            "summary": "Movie was not found",
                            "value": {"detail": "Movie was not found"},
                        },
                        "rating_not_found": {
                            "summary": "Rating was not found",
                            "value": {"detail": "Rating was not found"},
                        },
                    },
                },
            },
        },
        500: {
            "description": "Internal Server Error - An error occurred while processing the request.",
            "content": {
                "application/json": {
                    "example": {
                        "detail": "An error occurred while updating the rating."
                    }
                }
            },
        },
    },
)
async def update_movie_rating(
    movie_id: int,
    rating_data: RatingUpdateRequestSchema,
    current_user: UserModel = AnyAuthenticatedUser,
    db: AsyncSession = Depends(get_db),
) -> RatingUpdateResponseSchema:
    """
    Update a rating for a movie.

    Only authenticated users can perform this action.

    Update a rating for a movie on a 10-point scale.
    If a rating from the current user does not exist, a 404 error is raised.

        Args:
            movie_id (int): The unique identifier of the movie.
            rating_data (RatingUpdateRequestSchema): The rating value.
            current_user (UserModel): Authenticated user with required permissions.
            db (AsyncSession) The asynchronous database session.

        Returns:
            RatingUpdateResponseSchema: The updated rating.

        Raises:
            HTTPException:
                - 401 Unauthorized: If the token is expired, invalid, or the user does not exist.
                - 403 Forbidden - User does not have enough permissions.
                - 404 Not Found: If the movie or the rating is not found.
                - 500 Internal Server Error: If an error occurs while updating the rating.
    """
    stmt = select(MovieModel).where(MovieModel.id == movie_id)
    result = await db.execute(stmt)
    movie = result.scalar_one_or_none()

    if movie is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Movie was not found.",
        )

    stmt = select(RatingMovieModel).where(
        RatingMovieModel.user_id == current_user.id,
        RatingMovieModel.movie_id == movie_id,
    )
    result = await db.execute(stmt)
    rating = result.scalar_one_or_none()

    if rating is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Rating was not found.",
        )
    try:
        rating.rating = rating_data.rating
        await db.commit()
        await db.refresh(rating)
    except SQLAlchemyError as e:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An error occurred during rating updating.",
        ) from e

    return RatingUpdateResponseSchema.model_validate(rating)


@router.delete(
    "/movies/{movie_id}/rating/",
    summary="Delete a rating for a movie.",
    description="Delete the current user's rating for a movie",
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
                },
            },
        },
        403: {
            "description": "Forbidden - User does not have enough permissions.",
            "content": {
                "application/json": {"example": {"detail": "Not enough permissions"}}
            },
        },
        404: {
            "description": "Movie or rating was not found.",
            "content": {
                "application/json": {
                    "examples": {
                        "movie_not_found": {
                            "summary": "Movie was not found",
                            "value": {"detail": "Movie was not found"},
                        },
                        "rating_not_found": {
                            "summary": "Rating was not found",
                            "value": {"detail": "Rating was not found"},
                        },
                    },
                },
            },
        },
    },
    status_code=status.HTTP_204_NO_CONTENT,
)
async def delete_movie_rating(
    movie_id: int,
    current_user: UserModel = AnyAuthenticatedUser,
    db: AsyncSession = Depends(get_db),
) -> None:
    """
    Delete a rating for a movie.

    Only authenticated users can perform this action.

    Deletes the current user's rating for a movie.
    If the rating does not exist, a 404 error is raised.

    Args:
        movie_id (int): The unique identifier of the movie.
        current_user (UserModel): Authenticated user with required permissions.
        db (AsyncSession): The asynchronous database session.

    Raises:
        HTTPException:
            - 401 Unauthorized: If the token is expired, invalid, or the user does not exist.
            - 403 Forbidden - User does not have enough permissions.
            - 404 Not Found: If the movie or the rating is not found.
    """
    stmt = select(MovieModel).where(
        MovieModel.id == movie_id,
    )
    result = await db.execute(stmt)
    movie = result.scalar_one_or_none()

    if movie is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Movie was not found.",
        )

    stmt = select(RatingMovieModel).where(
        RatingMovieModel.user_id == current_user.id,
        RatingMovieModel.movie_id == movie_id,
    )
    result = await db.execute(stmt)
    rating = result.scalar_one_or_none()

    if rating is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Rating was not found.",
        )

    await db.delete(rating)
    await db.commit()
