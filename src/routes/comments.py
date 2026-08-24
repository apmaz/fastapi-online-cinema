from fastapi import APIRouter, Depends, HTTPException, Query, BackgroundTasks
from fastapi.security import HTTPBearer
from sqlalchemy import select, func
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession
from starlette import status

from src.config import get_accounts_email_notificator, get_settings
from src.notifications import EmailSenderInterface
from src.security.permissions import AnyAuthenticatedUser
from src.models import (
    UserModel,
    MovieModel,
    ReactionEnum,
    CommentModel,
    CommentReactionModel,
)

from src.database.session_sqlite import get_sqlite_db as get_db
from src.schemas import (
    MessageSchema,
    CommentCreateSchema,
    CommentUpdateSchema,
    CommentDetailSchema,
    CommentListResponseSchema,
    CommentReactionDetailSchema,
)

settings = get_settings()

router = APIRouter()
oauth2_scheme = HTTPBearer()


@router.post(
    "/movies/{movie_id}/comments/",
    response_model=CommentDetailSchema,
    summary="Create a comment for movie",
    description="Create a comment or reply for a movie",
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
            "description": "Not found - Movie or parent comment",
            "content": {
                "application/json": {
                    "examples": {
                        "movie_not_found": {
                            "summary": "Movie not found",
                            "value": {
                                "detail": "Movie with the given ID was not found."
                            },
                        },
                        "comment_not_found": {
                            "summary": "Parent comment not found",
                            "value": {
                                "detail": "Parent comment with the given ID was not found."
                            },
                        },
                    }
                }
            },
        },
        500: {
            "description": "Internal Server Error",
            "content": {
                "application/json": {
                    "example": {"detail": "An error occurred during comment creating."}
                }
            },
        },
    },
)
async def create_comment(
    movie_id: int,
    content_data: CommentCreateSchema,
    background_tasks: BackgroundTasks,
    current_user: UserModel = AnyAuthenticatedUser,
    db: AsyncSession = Depends(get_db),
    email_sender: EmailSenderInterface = Depends(get_accounts_email_notificator),
) -> CommentDetailSchema:
    """
    Create a comment or reply for a movie.

    Only authenticated users can perform this action.

    Allows an authenticated user to create a comment on a movie or reply
    to an existing comment. If `parent_id` is provided, an email notification is
    sent to the user who created the parent comment.

        movie_id: (int) The unique identifier of the movie.
        content_data (CommentCreateSchema): Contains the text of the comment and an optional parent_id.
        background_tasks: (BackgroundTasks) The background tasks to run.
        current_user (UserModel): Authenticated user with required permissions.
        db (AsyncSession): The asynchronous database session.
        email_sender (EmailSenderInterface): The asynchronous email sender.

    Returns:
        CommentDetailSchema: The details of the comment.

    Raises:
         HTTPException:
         - 401 Unauthorized if token has expired or invalid or user does not exist.
         - 403 Forbidden - User does not have enough permissions.
         - 404 Not Found if the movie or parent comment with the given ID is not found.
         - 500 Internal Server Error - An error occurred during comment creating.
    """
    stmt = select(MovieModel).where(MovieModel.id == movie_id)
    result = await db.execute(stmt)
    existing_movie = result.scalars().first()

    if not existing_movie:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Movie with the given ID was not found.",
        )

    parent_user_email = None

    if content_data.parent_id:
        stmt = (
            select(CommentModel)
            .where(CommentModel.id == content_data.parent_id)
            .where(CommentModel.movie_id == movie_id)
        )
        result = await db.execute(stmt)
        parent_comment = result.scalars().first()

        if not parent_comment:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Parent comment with the given ID was not found.",
            )

        stmt = select(UserModel).where(UserModel.id == parent_comment.user_id)
        result = await db.execute(stmt)
        parent_comment_user = result.scalars().first()

        if parent_comment_user:
            parent_user_email = parent_comment_user.email

    try:
        new_comment = CommentModel(
            user_id=current_user.id,
            movie_id=movie_id,
            content=content_data.content,
            parent_id=content_data.parent_id,
        )
        db.add(new_comment)
        await db.commit()
        await db.refresh(new_comment)
    except SQLAlchemyError:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An error occurred during comment creating.",
        )
    if parent_user_email:
        comment_link = f"{settings.BASE_URL}{settings.API_VERSION_PREFIX}/movies/comments/{content_data.parent_id}"
        background_tasks.add_task(
            email_sender.send_reply_comment_email,
            email=parent_user_email,
            comment_link=comment_link,
            sender_user_email=current_user.email,
        )

    return CommentDetailSchema.model_validate(new_comment)


@router.get(
    "/comments/{comment_id}/",
    response_model=CommentDetailSchema,
    summary="Get a comment",
    description="Get a comment by ID",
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
            "description": "Not Found - Comment with the received id not found.",
            "content": {
                "application/json": {
                    "example": {"detail": "Comment with the given ID was not found."}
                }
            },
        },
    },
)
async def get_comment_by_id(
    comment_id: int,
    current_user: UserModel = AnyAuthenticatedUser,
    db: AsyncSession = Depends(get_db),
) -> CommentDetailSchema:
    """
    Endpoint for retrieving a comment by ID.

    Only authenticated users can perform this action.

    Returns a detail information of comment.

    Args:
        comment_id (int) Comment ID.
        current_user (UserModel): Authenticated user with required permissions.
        db (AsyncSession): The asynchronous database session.

    Returns:
        CommentDetailSchema: Returns detailed information about a comment.

    Raises:
        HTTPException:
            - 401 Unauthorized if token has expired or invalid or user does not exist.
            - 403 Forbidden - User does not have enough permissions.
            - 404 Not found if a comment with the received ID not found.
    """
    stmt = select(CommentModel).where(CommentModel.id == comment_id)
    result = await db.execute(stmt)
    comment = result.scalars().first()

    if not comment:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Comment with the given ID was not found.",
        )

    count_like_stmt = select(func.count()).where(
        CommentReactionModel.comment_id == comment.id,
        CommentReactionModel.value == ReactionEnum.LIKE,
    )
    result = await db.execute(count_like_stmt)
    like_reaction = result.scalar_one()

    count_dislike_stmt = select(func.count()).where(
        CommentReactionModel.comment_id == comment.id,
        CommentReactionModel.value == ReactionEnum.DISLIKE,
    )
    result = await db.execute(count_dislike_stmt)
    dislike_reaction = result.scalar_one()

    comment.like_reaction = like_reaction
    comment.dislike_reaction = dislike_reaction

    return CommentDetailSchema.model_validate(comment)


@router.patch(
    "/comments/{comment_id}/",
    response_model=CommentDetailSchema,
    summary="Update a comment",
    description="Update a comment by ID",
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
            "description": "Not Found - Comment with the given ID was not found.",
            "content": {
                "application/json": {
                    "example": {"detail": "Comment with the given ID was not found."}
                }
            },
        },
        500: {
            "description": "Internal Server Error",
            "content": {
                "application/json": {
                    "example": {"detail": "An error occurred during comment updating."}
                }
            },
        },
    },
)
async def update_comment(
    comment_id: int,
    content_data: CommentUpdateSchema,
    current_user: UserModel = AnyAuthenticatedUser,
    db: AsyncSession = Depends(get_db),
) -> CommentDetailSchema:
    """
    Endpoint for updating a comment.

    Allows an authenticated user to update their own comment on a movie.

        comment_id: (int) Comment ID.
        content_data (CommentUpdateSchema): Contains the text of the comment.
        current_user (UserModel): Authenticated user with required permissions.
        db (AsyncSession): The asynchronous database session.

    Returns:
        CommentDetailSchema: The details of the comment.

    Raises:
         HTTPException:
         - 401 Unauthorized if token has expired or invalid or user does not exist.
         - 403 Forbidden - User does not have enough permissions.
         - 404 Not Found if the comment with the given ID is not found.
         - 500 Internal Server Error - An error occurred during comment updating.
    """
    stmt = select(CommentModel).where(
        CommentModel.id == comment_id)
    result = await db.execute(stmt)
    comment = result.scalars().first()

    if not comment:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Comment with the given ID was not found.",
        )

    elif comment.user_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You cannot update this comment.",
        )

    try:
        comment.content = content_data.content
        await db.commit()
        await db.refresh(comment)
    except SQLAlchemyError:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An error occurred during comment updating.",
        )

    return CommentDetailSchema.model_validate(comment)


@router.delete(
    "/comments/{comment_id}/",
    summary="Delete a comment",
    description="Delete a comment by ID",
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
            "description": "Comment not found.",
            "content": {
                "application/json": {
                    "example": {"detail": "Comment with the given ID was not found."}
                }
            },
        },
    },
    status_code=204,
)
async def delete_comment_by_id(
    comment_id: int,
    current_user: UserModel = AnyAuthenticatedUser,
    db: AsyncSession = Depends(get_db),
) -> None:
    """
    Delete a comment by ID.

    This function deletes a comment identified by its unique ID.
    Allows an authenticated user to delete their own comment on a movie.
    If the comment does not exist, a 404 error is raised.

    Args:
        comment_id (int) The unique identifier of the comment to delete.
        current_user (UserModel): Authenticated user with required permissions.
        db (AsyncSession): The asynchronous database session.

    Raises:
        HTTPException:
            - 401 Unauthorized if token has expired or invalid or user does not exist.
            - 403 Forbidden - User does not have enough permissions.
            - 404 Not found error if the comment with the given ID is not found.
    """

    stmt = select(CommentModel).where(
        CommentModel.id == comment_id
    )
    result = await db.execute(stmt)
    comment = result.scalars().first()

    if not comment:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Comment with the given ID was not found.",
        )

    elif comment.user_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You cannot delete this comment.",
        )

    await db.delete(comment)
    await db.commit()


@router.get(
    "/movies/{movie_id}/comments/",
    response_model=CommentListResponseSchema,
    summary="Get a paginated list of comments for a movie",
    description="Get a paginated list of comments for a movie. The response includes "
    "details about the comments, total pages, and total items, along with links to the "
    "previous and next pages if applicable.",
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
            "description": "Movie not found.",
            "content": {
                "application/json": {"example": {"detail": "Movie not found."}}
            },
        },
    },
)
async def get_movie_comments_list(
    movie_id: int,
    page: int = Query(1, ge=1, description="Page number (1-based index)"),
    per_page: int = Query(10, ge=1, le=20, description="Number of items per page"),
    current_user: UserModel = AnyAuthenticatedUser,
    db: AsyncSession = Depends(get_db),
) -> CommentListResponseSchema:
    """
    Get a paginated list of comments for a movie by ID

    Only authenticated users can perform this action.

    Get a paginated list of comments for a movie. The response includes "
    "details about the comments, total pages, and total items, along with links to the "
    "previous and next pages if applicable.",

    movie_id (int) The unique identifier of the movie to update.
    page (int) The page number to retrieve (1-based index, must be >= 1).
    per_page (int) The number of items to display per page (must be between 1 and 20).
    db (AsyncSession): The asynchronous database session.

    Return:
        CommentListResponseSchema: response containing the paginated list of comments for a movie by ID.

    Raises:
        HTTPException:
            - 401 Unauthorized if token has expired or invalid or user does not exist.
            - 403 Forbidden - User does not have enough permissions.
            - 404 Not Found - Movie with the given ID was not found.
    """
    stmt = select(MovieModel).where(MovieModel.id == movie_id)
    result = await db.execute(stmt)
    movie = result.scalars().first()

    if not movie:
        raise HTTPException(status_code=404, detail="Movie not found.")

    offset = (page - 1) * per_page
    count_stmt = select(func.count(CommentModel.id)).where(
        CommentModel.movie_id == movie_id
    )
    total_items = (await db.execute(count_stmt)).scalar() or 0

    stmt = (
        select(CommentModel)
        .where(CommentModel.movie_id == movie_id)
        .order_by(CommentModel.created_at.desc())
        .offset(offset)
        .limit(per_page)
    )

    comments = (await db.execute(stmt)).scalars().all()

    comments_list = [
        CommentDetailSchema.model_validate(comment) for comment in comments
    ]

    total_pages = (total_items + per_page - 1) // per_page

    response = CommentListResponseSchema(
        comments=comments_list,
        prev_page=(
            f"/cinema/movies/{movie_id}/comments/?page={page - 1}&per_page={per_page}"
            if page > 1
            else None
        ),
        next_page=(
            f"/cinema/movies/{movie_id}/comments/?page={page + 1}&per_page={per_page}"
            if page < total_pages
            else None
        ),
        total_pages=total_pages,
        total_items=total_items,
    )

    return response


@router.post(
    "/comments/{comment_id}/reactions/",
    response_model=CommentReactionDetailSchema | MessageSchema,
    summary="Create, update, delete a comment reaction",
    description=(
        "Allows an authenticated user to like or dislike a comment that is not their own. "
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
                "application/json": {
                    "examples": {
                        "User cannot react to your own comment": {
                            "summary": "User cannot react to your own comment.",
                            "value": {
                                "detail": "You cannot react to your own comment."
                            },
                        },
                        "User does not have enough permissions": {
                            "summary": "User does not have enough permissions.",
                            "value": {"detail": "Not enough permissions"},
                        },
                    }
                }
            },
        },
        404: {
            "description": "Comment not found.",
            "content": {
                "application/json": {
                    "example": {"detail": "Comment with the given ID was not found."}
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
async def create_comment_reaction(
    comment_id: int,
    reaction_value: ReactionEnum,
    background_tasks: BackgroundTasks,
    current_user: UserModel = AnyAuthenticatedUser,
    db: AsyncSession = Depends(get_db),
    email_sender: EmailSenderInterface = Depends(get_accounts_email_notificator),
) -> CommentReactionDetailSchema | MessageSchema:
    """
    Create or update or delete a reaction for comment.

    Only authenticated users can perform this action.

    Allows an authenticated user to like or dislike a comment that is not their own.
    If a reaction already exists and its value equals the requested value,
    it will be deleted. Otherwise, it will be updated. If the reaction is a like,
    the comment owner receives an email notification.

    Args:
        comment_id (int): The unique identifier of the comment.
        reaction_value (ReactionEnum): The reaction value ("like" or "dislike").
        current_user (UserModel): Authenticated user with required permissions.
        db (AsyncSession): The asynchronous database session.
        background_tasks: (BackgroundTasks) The background tasks to run.
        email_sender (EmailSenderInterface): The asynchronous email sender.

    Returns:
        CommentReactionDetailSchema: The details of the reaction.
        MessageSchema: Reaction was successfully deleted.

    Raises:
         HTTPException:
         - 401 Unauthorized if token has expired or invalid or user does not exist.
         - 403 Forbidden if user try creating a reaction to your own comment or user
         does not have enough permissions.
         - 404 Not Found if the comment with the given ID is not found.
         - 500 Internal Server Error - An error occurred during reaction creating.
    """
    stmt = select(CommentModel).where(CommentModel.id == comment_id)
    result = await db.execute(stmt)
    comment = result.scalars().first()

    if not comment:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Comment with the given ID was not found.",
        )

    if comment.user_id == current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You cannot react to your own comment.",
        )

    stmt = select(CommentReactionModel).where(
        (CommentReactionModel.user_id == current_user.id),
        (CommentReactionModel.comment_id == comment_id),
    )
    result = await db.execute(stmt)
    reaction = result.scalars().first()

    try:
        if reaction and reaction.value == reaction_value:
            await db.delete(reaction)
            await db.commit()

            return MessageSchema(
                message="Reaction to a comment was successfully deleted."
            )

        elif reaction is None:
            reaction = CommentReactionModel(
                comment_id=comment_id, user_id=current_user.id, value=reaction_value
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

    if reaction_value == "like":
        stmt = select(UserModel).where(UserModel.id == comment.user_id)
        result = await db.execute(stmt)
        user = result.scalars().first()

        comment_link = (
            f"{settings.BASE_URL}{settings.API_VERSION_PREFIX}/comments/{comment.id}"
        )
        background_tasks.add_task(
            email_sender.send_like_comment_email,
            email=user.email,
            comment_link=comment_link,
            sender_user_email=current_user.email,
        )

    return CommentReactionDetailSchema.model_validate(reaction)
