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
    MovieReactionModel,
    ReactionEnum,
)

from src.database.session_sqlite import get_sqlite_db as get_db
from src.schemas import (
    MovieReactionDetailSchema,
    MessageSchema,
)

settings = get_settings()

router = APIRouter()
oauth2_scheme = HTTPBearer()


@router.post(
    "/movies/{movie_id}/reactions/",
    response_model=MovieReactionDetailSchema | MessageSchema,
    summary="Create or update or delete a movie reaction",
    description=(
        "Allows an authenticated user to like or dislike a movie. "
        "If a reaction already exists and its value equals the requested value, "
        "it will be deleted. Otherwise, it will be updated."
    ),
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
        500: {
            "description": "Internal Server Error - An error occurred while processing the request.",
            "content": {
                "application/json": {
                    "example": {"detail": "An error occurred during reaction creating."}
                }
            },
        },
    },
)
async def create_movie_reaction(
    movie_id: int,
    reaction_value: ReactionEnum,
    current_user: UserModel = AnyAuthenticatedUser,
    db: AsyncSession = Depends(get_db),
) -> MovieReactionDetailSchema | MessageSchema:
    """
    Create or update or delete a reaction for movie.

    Only authenticated users can perform this action.

    "Allows an authenticated user to like or dislike a movie. "
    "If a reaction already exists and its value equals the requested value, "
    "it will be deleted. Otherwise, it will be updated."

    Args:
        movie_id (int): The unique identifier of the movie.
        reaction_value (ReactionEnum): The reaction value ("like" or "dislike").
        current_user (UserModel): Authenticated user with required permissions.
        db (AsyncSession): The asynchronous database session.

    Returns:
        ReactionDetailSchema: The details of the reaction.
        MessageSchema: Reaction was successfully deleted.

    Raises:
         HTTPException:
         - 401 Unauthorized if token has expired or invalid or user does not exist.
         - 403 Forbidden - User does not have enough permissions.
         - 404 Not Found if the movie with the given ID is not found.
         - 500 Internal Server Error - An error occurred during reaction creating.
    """
    stmt = select(MovieModel).where(MovieModel.id == movie_id)
    result = await db.execute(stmt)
    existing_movie = result.scalars().first()

    if not existing_movie:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Movie with the given ID was not found.",
        )
    stmt = select(MovieReactionModel).where(
        (MovieReactionModel.user_id == current_user.id),
        (MovieReactionModel.movie_id == movie_id),
    )
    result = await db.execute(stmt)
    reaction = result.scalars().first()

    try:
        if reaction and reaction.value == reaction_value:
            await db.delete(reaction)
            await db.commit()

            return MessageSchema(message="Reaction was successfully deleted.")

        elif reaction is None:
            reaction = MovieReactionModel(
                movie_id=movie_id, user_id=current_user.id, value=reaction_value
            )
        else:
            reaction.value = reaction_value

        db.add(reaction)
        await db.commit()
        await db.refresh(reaction)
    except SQLAlchemyError as e:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An error occurred during reaction creating.",
        ) from e

    return MovieReactionDetailSchema.model_validate(reaction)
