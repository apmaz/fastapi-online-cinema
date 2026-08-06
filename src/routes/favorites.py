from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.security import HTTPBearer
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload
from starlette import status

from src.config import get_settings
from src.security.permissions import AnyAuthenticatedUser
from src.models import (
    UserModel,
    StarModel,
    DirectorModel,
    MovieModel,
    MovieReactionModel,
    ReactionEnum,
    FavoriteMovieModel,
)

from src.database.session_sqlite import get_sqlite_db as get_db
from src.schemas import (
    MovieDetailSchema,
    MovieListItemSchema,
    FavoriteCreateResponseSchema,
    FavoriteListResponseSchema,
)

settings = get_settings()

router = APIRouter()
oauth2_scheme = HTTPBearer()


@router.post(
    "/movies/{movie_id}/favorite/",
    response_model=FavoriteCreateResponseSchema,
    summary="Add a movie to favorite",
    description="Add a movie to favorite by ID",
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
            "description": "Movie with the given ID was already favorite.",
            "content": {
                "application/json": {
                    "example": {
                        "detail": "Movie with the given ID was already favorite."
                    }
                }
            },
        },
    },
)
async def add_movie_favorite(
    movie_id: int,
    current_user: UserModel = AnyAuthenticatedUser,
    db: AsyncSession = Depends(get_db),
) -> FavoriteCreateResponseSchema:
    """
    Add a movie to favorite

    Only authenticated users can perform this action.

    Allows an authenticated user can to add a movie to favorite list

    Args:
        movie_id (int): The unique identifier of the movie.
        current_user (UserModel): get current user.
        current_user (UserModel): Authenticated user with required permissions.
        db (AsyncSession): The asynchronous database session.

    Returns:
        FavoriteCreateResponseSchema: The details of the creating favorite.

    Raises:
         HTTPException:
         - 401 Unauthorized if token has expired or invalid or user does not exist.
         - 403 Forbidden - User does not have enough permissions.
         - 404 Not Found if the movie with the given ID is not found.
         - 409 Conflict - If the movie with the given ID was already favorite.
    """
    stmt = select(MovieModel).where(MovieModel.id == movie_id)
    result = await db.execute(stmt)
    movie = result.scalars().first()

    if not movie:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Movie with the given ID was not found.",
        )

    stmt = select(FavoriteMovieModel).where(
        FavoriteMovieModel.movie_id == movie_id,
        FavoriteMovieModel.user_id == current_user.id,
    )
    result = await db.execute(stmt)
    existing_favorite = result.scalars().first()

    if existing_favorite:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Movie with the given ID was already favorite.",
        )

    new_favorite_movie = FavoriteMovieModel(
        movie_id=movie_id,
        user_id=current_user.id,
    )
    db.add(new_favorite_movie)
    await db.commit()
    await db.refresh(new_favorite_movie)

    return FavoriteCreateResponseSchema.model_validate(new_favorite_movie)


@router.get(
    "/me/favorites/",
    response_model=FavoriteListResponseSchema,
    summary="Get a paginated list of favorite movies",
    description="This endpoint retrieves a paginated list of favorite movies from the database with "
    "the ability to search by name, description, actor, director and filter by year and IMDb "
    "and sort by price, year, votes. Clients can specify the `page` number and the number "
    "of items per page using `per_page`. The response includes details about the movies, "
    "total pages, and total items, along with links to the previous and next pages if applicable.",
    responses={
        400: {
            "description": "Invalid input 'sort_by' value.",
            "content": {
                "application/json": {
                    "example": {
                        "detail": "Invalid 'sort_by' value. "
                        "Please enter one of correct value (price, year, votes)."
                    }
                }
            },
        },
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
    },
)
async def get_favorites(
    page: int = Query(1, ge=1, description="Page number (1-based index)"),
    per_page: int = Query(10, ge=1, le=20, description="Number of items per page"),
    name: str | None = Query(default=None, description="Search by movie name."),
    description: str | None = Query(
        default=None, description="Search by description movie."
    ),
    actor: str | None = Query(default=None, description="Search by actors."),
    director: str | None = Query(default=None, description="Search by director."),
    year: int | None = Query(default=None, description="Filter by year."),
    imdb: float | None = Query(default=None, description="Filter by IMDb."),
    sort_by: str | None = Query(
        default=None, description="Sort by price, year and votes fields."
    ),
    db: AsyncSession = Depends(get_db),
    current_user: UserModel = AnyAuthenticatedUser,
) -> FavoriteListResponseSchema:
    """
    Fetch a paginated list of movies from the database (asynchronously)
    with the ability to search by name, description, actor, director,
    filter by year and IMDb and sort by price, year, votes.

    Only authenticated users can perform this action.

    This function retrieves a paginated list of movies with the ability to search by name,
    description, actor, director, filter by year and IMDb and sort by price, year, votes,
    allowing the client to specify the page number and the number of items per page.
    It calculates the total pages and provides links to the previous and next pages when applicable.

    Args:
        page (int) The page number to retrieve (1-based index, must be >= 1).
        per_page (int) The number of items to display per page (must be between 1 and 20).
        name (str) The name of the movie.
        description (str) The description of the movie.
        actor (str) The actor of the movie.
        director (str) The director of the movie.
        year (int) Release year of the movie.
        imdb (float) The imdb score of the movie.
        sort_by (str) The field for sorting by price, year, votes.
        db (AsyncSession): The asynchronous database session.
        current_user (UserModel): Authenticated user with required permissions.

    Return:
        FavoriteListResponseSchema: a list of movies.

    Raises:
        HTTPException:
            - 400 Invalid input error if invalid input 'sort_by' value.
            - 401 Unauthorized if token has expired or invalid or user does not exist.
            - 403 Forbidden - User does not have enough permissions.
    """
    offset = (page - 1) * per_page
    filter_condition = []

    if name:
        filter_condition.append(MovieModel.name.ilike(f"%{name}%"))

    if description:
        filter_condition.append(MovieModel.description.ilike(f"%{description}%"))

    if actor:
        filter_condition.append(
            MovieModel.stars.any(StarModel.name.ilike(f"%{actor}%"))
        )

    if director:
        filter_condition.append(
            MovieModel.directors.any(DirectorModel.name.ilike(f"%{director}%"))
        )

    if year:
        filter_condition.append(MovieModel.year == year)

    if imdb:
        filter_condition.append(MovieModel.imdb >= imdb)

    count_stmt = (
        select(func.count(MovieModel.id))
        .join(FavoriteMovieModel, FavoriteMovieModel.movie_id == MovieModel.id)
        .where(FavoriteMovieModel.user_id == current_user.id)
    )

    if filter_condition:
        count_stmt = count_stmt.where(*filter_condition)

    total_items = (await db.execute(count_stmt)).scalar() or 0

    allow_sort_field = (
        "price",
        "year",
        "votes",
    )

    if sort_by:
        if sort_by not in allow_sort_field:
            raise HTTPException(
                status_code=400,
                detail="Invalid 'sort_by' value. "
                "Please enter one of correct value (price, year, votes).",
            )
        order_by = MovieModel.default_order_by(attr=sort_by, order_by="asc")
    else:
        order_by = MovieModel.default_order_by(attr="id", order_by="asc")

    stmt = (
        select(MovieModel)
        .join(FavoriteMovieModel, FavoriteMovieModel.movie_id == MovieModel.id)
        .where(FavoriteMovieModel.user_id == current_user.id)
    )

    if order_by:
        stmt = stmt.order_by(*order_by)

    if filter_condition:
        stmt = stmt.where(*filter_condition)

    stmt = stmt.options(
        selectinload(MovieModel.stars),
        selectinload(MovieModel.directors),
        selectinload(MovieModel.genres),
    )
    stmt = stmt.offset(offset).limit(per_page)
    movies = (await db.execute(stmt)).scalars().unique().all()
    movie_list = [MovieListItemSchema.model_validate(movie) for movie in movies]
    total_pages = (total_items + per_page - 1) // per_page
    response = FavoriteListResponseSchema(
        favorites=movie_list,
        prev_page=(
            f"/cinema/me/favorites/?page={page - 1}&per_page={per_page}"
            if page > 1
            else None
        ),
        next_page=(
            f"/cinema/me/favorites/?page={page + 1}&per_page={per_page}"
            if page < total_pages
            else None
        ),
        total_pages=total_pages,
        total_items=total_items,
    )

    return response


@router.get(
    "/me/favorites/{movie_id}/",
    response_model=MovieDetailSchema,
    summary="Get a movie from favorite list",
    description="Get a movie from the current user's favorite list by ID",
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
                    "example": {
                        "detail": "Movie with the given ID not found in user's favorite movies."
                    }
                }
            },
        },
    },
)
async def get_favorite_movie(
    movie_id: int,
    current_user: UserModel = AnyAuthenticatedUser,
    db: AsyncSession = Depends(get_db),
) -> MovieDetailSchema:
    """
    Get a movie from the current user's favorite list by ID.

    Allows an authenticated user can to get a movie from favorite list by ID

    Args:
        movie_id (int): The unique identifier of the movie.
        current_user (UserModel): Authenticated user with required permissions.
        db (AsyncSession): The asynchronous database session.

    Returns:
        MovieDetailSchema: The details a movie from the favorite list.

    Raises:
         HTTPException:
            - 401 Unauthorized if token has expired or invalid or user does not exist.
            - 403 Forbidden - User does not have enough permissions.
            - 404 Not Found if the movie with the given ID not found in user's favorite movies.
    """
    stmt = (
        select(MovieModel)
        .where(
            MovieModel.id == movie_id,
            MovieModel.favorite_movies.any(
                FavoriteMovieModel.user_id == current_user.id
            ),
        )
        .options(
            selectinload(MovieModel.stars),
            selectinload(MovieModel.directors),
            selectinload(MovieModel.genres),
            selectinload(MovieModel.certification),
        )
    )
    result = await db.execute(stmt)
    movie = result.scalars().first()

    if not movie:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Movie with the given ID not found in user's favorite movies.",
        )

    count_like_stmt = select(func.count()).where(
        MovieReactionModel.movie_id == movie_id,
        MovieReactionModel.value == ReactionEnum.LIKE,
    )
    result = await db.execute(count_like_stmt)
    like_reaction = result.scalar_one()

    count_dislike_stmt = select(func.count()).where(
        MovieReactionModel.movie_id == movie_id,
        MovieReactionModel.value == ReactionEnum.DISLIKE,
    )
    result = await db.execute(count_dislike_stmt)
    dislike_reaction = result.scalar_one()

    movie.like_reaction = like_reaction
    movie.dislike_reaction = dislike_reaction

    return MovieDetailSchema.model_validate(movie)


@router.delete(
    "/movies/{movie_id}/favorite/",
    summary="Delete a favorite movie from the favorite list",
    description="Delete a favorite movie from the favorite list by ID",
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
            "description": "Movie not found in user's favorite list.",
            "content": {
                "application/json": {
                    "example": {
                        "detail": "Movie with the given ID not in your favorite."
                    }
                },
            },
        },
    },
    status_code=status.HTTP_204_NO_CONTENT,
)
async def delete_movie_favorite(
    movie_id: int,
    current_user: UserModel = AnyAuthenticatedUser,
    db: AsyncSession = Depends(get_db),
) -> None:
    """
    Delete a favorite movie from the favorite list by ID.

    Only authenticated users can perform this action.

    This function deletes a favorite movie from the favorite list by ID.
    If the movie does not exist, a 404 error is raised.

    Args:
        movie_id (int) The unique identifier of the movie to delete.
        current_user (UserModel): Authenticated user with required permissions.
        db (AsyncSession): The asynchronous database session.

    Raises:
        HTTPException:
            - 401 Unauthorized if token has expired or invalid or user does not exist.
            - 403 Forbidden - User does not have enough permissions.
            - 404 Not found if the movie is not in user's favorite list.
    """
    stmt = select(FavoriteMovieModel).where(
        FavoriteMovieModel.movie_id == movie_id,
        FavoriteMovieModel.user_id == current_user.id,
    )
    result = await db.execute(stmt)
    favorite_movie = result.scalars().first()

    if favorite_movie is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Movie with the given ID not in your favorite.",
        )

    await db.delete(favorite_movie)
    await db.commit()
