from fastapi import APIRouter, Depends, HTTPException, Query, BackgroundTasks
from fastapi.security import HTTPBearer
from sqlalchemy import select, func, delete
from sqlalchemy.exc import SQLAlchemyError, IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload, selectinload
from starlette import status

from src.config import get_accounts_email_notificator, get_settings
from src.notifications import EmailSenderInterface
from src.security.permissions import ModeratorOrAdmin, AnyAuthenticatedUser
from src.models import (
    UserModel,
    GenreModel,
    StarModel,
    DirectorModel,
    CertificationModel,
    MovieModel,
    MovieReactionModel,
    ReactionEnum,
    CommentModel,
    CommentReactionModel,
    FavoriteMovieModel,
    movie_genres,
    movie_stars,
    movie_directors,
    RatingMovieModel,
    CartModel,
    CartItemModel,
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
    GenreCreateRequestSchema,
    GenreCreateResponseSchema,
    GenreUpdateRequestSchema,
    GenreUpdateResponseSchema,
    GenreListResponseSchema,
    GenreDetailResponseSchema,
    GenreItemSchema,
    StarCreateRequestSchema,
    StarCreateResponseSchema,
    StarUpdateRequestSchema,
    StarUpdateResponseSchema,
    StarListResponseSchema,
    StarDetailResponseSchema,
    StarItemSchema,
    MovieCreateSchema,
    MovieUpdateSchema,
    MovieDetailSchema,
    MovieListResponseSchema,
    MovieListItemSchema,
    MovieReactionDetailSchema,
    MessageSchema,
    CommentCreateSchema,
    CommentUpdateSchema,
    CommentDetailSchema,
    CommentListResponseSchema,
    CommentReactionDetailSchema,
    FavoriteCreateResponseSchema,
    FavoriteListResponseSchema,
    RatingCreateRequestSchema,
    RatingCreateResponseSchema,
    RatingUpdateRequestSchema,
    RatingUpdateResponseSchema,
)

settings = get_settings()

router = APIRouter()
oauth2_scheme = HTTPBearer()


@router.post(
    "/directors/",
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
    "/directors/{director_id}/",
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
            "description": "Conflict - Genre with received name already exists.",
            "content": {
                "application/json": {
                    "example": {"detail": "Genre with received name already exists."}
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
    "/directors/",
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

    return DirectorListResponseSchema(movies=response)


@router.get(
    "/directors/{director_id}/",
    response_model=DirectorDetailResponseSchema,
    summary="Get detailed information about a director by ID, with a paginated list of movies that belong to it"
    "with the ability to search by name, description, actor, director, filter by year and IMDb "
    "and sort by price, year, votes",
    description="This endpoint retrieves detailed information about a director by ID, along with "
    "a paginated list of movies. It supports searching by name, description, actor, "
    "and director, as well as filtering by year and IMDb rating, and sorting by price, "
    "year, and votes. Clients can specify the page number and the number of items per page"
    " using the 'per_page' parameter. The response includes detailed information "
    "about the genre and the movies that belong to it, as well as the total number of pages "
    "and items, along with links to the previous and next pages if applicable.",
    responses={
        400: {
            "description": "Bad Request - Invalid 'sort_by' value.",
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
    current_user: UserModel = AnyAuthenticatedUser,
    db: AsyncSession = Depends(get_db),
) -> DirectorDetailResponseSchema:
    """
    Retrieves detailed information about a director by ID, with a paginated list of movies
    that belong to it with the ability to search by name, description, actor, director,
    filter by year and IMDb and sort by price, year, votes.

    Only authenticated users can perform this action.

    This function retrieves detailed information about a director, with a paginated list of movies
    that belong to it with the ability to search by name, description, actor, director, filter
    by year and IMDb and sort by price, year, votes, allowing the client to specify the page number
    and the number of items per page. It calculates the total pages and provides links to the
    previous and next pages when applicable.

    Args:
        director_id (int) The unique identifier of the director.
        page (int) The page number to retrieve (1-based index, must be >= 1).
        per_page (int) The number of items to display per page (must be between 1 and 20).
        name (str) The name of the movie.
        description (str) The description of the movie.
        actor (str) The actor of the movie.
        director (str) The director of the movie.
        year (int) Release year of the movie.
        imdb (float) The imdb score of the movie.
        sort_by (str) The field for sorting by price, year, votes.
        current_user (UserModel): Authenticated user with required permissions.
        db (AsyncSession): The asynchronous database session.

    Return:
        DirectorDetailResponseSchema: response detailed information about a director by ID,
        with a paginated list of movies that belong to it.

    Raises:
        HTTPException:
            - 400 Invalid input error if invalid input 'sort_by' value.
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

    count_stmt = select(func.count(MovieModel.id)).where(
        MovieModel.directors.any(DirectorModel.id == director_id)
    )

    if filter_condition:
        count_stmt = count_stmt.where(*filter_condition)

    total_items = (await db.execute(count_stmt)).scalar() or 0
    allow_sort_field = ("price", "year", "votes")

    if sort_by:
        if sort_by not in allow_sort_field:
            raise HTTPException(
                status.HTTP_400_BAD_REQUEST,
                detail="Invalid 'sort_by' value. "
                "Please enter one of correct value (price, year, votes).",
            )
        order_by = MovieModel.default_order_by(attr=sort_by, order_by="asc")
    else:
        order_by = MovieModel.default_order_by(attr="id", order_by="asc")

    stmt = select(MovieModel)
    if order_by:
        stmt = stmt.order_by(*order_by)

    if filter_condition:
        stmt = stmt.where(*filter_condition)

    stmt = stmt.options(
        selectinload(MovieModel.stars),
        selectinload(MovieModel.directors),
        selectinload(MovieModel.genres),
    ).where(MovieModel.directors.any(DirectorModel.id == director_id))

    stmt = stmt.offset(offset).limit(per_page)
    movies = (await db.execute(stmt)).scalars().unique().all()

    movie_list = [MovieListItemSchema.model_validate(movie) for movie in movies]
    total_pages = (total_items + per_page - 1) // per_page
    response = DirectorDetailResponseSchema(
        director_id=db_director.id,
        director_name=db_director.name,
        movies=movie_list,
        prev_page=(
            f"/cinema/directors/{director_id}/?page={page - 1}&per_page={per_page}"
            if page > 1
            else None
        ),
        next_page=(
            f"/cinema/directors/{director_id}/?page={page + 1}&per_page={per_page}"
            if page < total_pages
            else None
        ),
        total_pages=total_pages,
        total_items=total_items,
    )

    return response


@router.delete(
    "/directors/{director_id}/",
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


@router.post(
    "/genres/",
    response_model=GenreCreateResponseSchema,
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

    return GenreCreateResponseSchema.model_validate(new_genre)


@router.patch(
    "/genres/{genre_id}/",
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

    return GenreUpdateResponseSchema.model_validate(db_genre)


@router.get(
    "/genres/",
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

    return GenreListResponseSchema(movies=response)


@router.get(
    "/genres/{genre_id}/",
    response_model=GenreDetailResponseSchema,
    summary="Get detailed information about a genre by ID, with a paginated list of movies that belong to it"
    "with the ability to search by name, description, actor, director, filter by year and IMDb "
    "and sort by price, year, votes",
    description="This endpoint retrieves detailed information about a genre by ID, along with "
    "a paginated list of movies. It supports searching by name, description, actor, "
    "and director, as well as filtering by year and IMDb rating, and sorting by price, "
    "year, and votes. Clients can specify the page number and the number of items per page"
    " using the 'per_page' parameter. The response includes detailed information "
    "about the genre and the movies that belong to it, as well as the total number of pages "
    "and items, along with links to the previous and next pages if applicable.",
    responses={
        400: {
            "description": "Bad Request - Invalid 'sort_by' value.",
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
    current_user: UserModel = AnyAuthenticatedUser,
    db: AsyncSession = Depends(get_db),
) -> GenreDetailResponseSchema:
    """
    Retrieves detailed information about a genre by ID, with a paginated list of movies
    that belong to it with the ability to search by name, description, actor, director,
    filter by year and IMDb and sort by price, year, votes.

    Only authenticated users can perform this action.

    This function retrieves detailed information about a genre, with a paginated list of movies
    that belong to it with the ability to search by name, description, actor, director, filter
    by year and IMDb and sort by price, year, votes, allowing the client to specify the page number
    and the number of items per page. It calculates the total pages and provides links to the
    previous and next pages when applicable.

    Args:
        genre_id (int) The unique identifier of the genre.
        page (int) The page number to retrieve (1-based index, must be >= 1).
        per_page (int) The number of items to display per page (must be between 1 and 20).
        name (str) The name of the movie.
        description (str) The description of the movie.
        actor (str) The actor of the movie.
        director (str) The director of the movie.
        year (int) Release year of the movie.
        imdb (float) The imdb score of the movie.
        sort_by (str) The field for sorting by price, year, votes.
        current_user (UserModel): Authenticated user with required permissions.
        db (AsyncSession): The asynchronous database session.

    Return:
        GenreDetailResponseSchema: response detailed information about a genre by ID,
        with a paginated list of movies that belong to it.

    Raises:
        HTTPException:
            - 400 Invalid input error if invalid input 'sort_by' value.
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

    count_stmt = select(func.count(MovieModel.id)).where(
        MovieModel.genres.any(GenreModel.id == genre_id)
    )

    if filter_condition:
        count_stmt = count_stmt.where(*filter_condition)

    total_items = (await db.execute(count_stmt)).scalar() or 0
    allow_sort_field = ("price", "year", "votes")

    if sort_by:
        if sort_by not in allow_sort_field:
            raise HTTPException(
                status.HTTP_400_BAD_REQUEST,
                detail="Invalid 'sort_by' value. "
                "Please enter one of correct value (price, year, votes).",
            )
        order_by = MovieModel.default_order_by(attr=sort_by, order_by="asc")
    else:
        order_by = MovieModel.default_order_by(attr="id", order_by="asc")

    stmt = select(MovieModel)
    if order_by:
        stmt = stmt.order_by(*order_by)

    if filter_condition:
        stmt = stmt.where(*filter_condition)

    stmt = stmt.options(
        selectinload(MovieModel.stars),
        selectinload(MovieModel.directors),
        selectinload(MovieModel.genres),
    ).where(MovieModel.genres.any(GenreModel.id == genre_id))

    stmt = stmt.offset(offset).limit(per_page)
    movies = (await db.execute(stmt)).scalars().unique().all()

    movie_list = [MovieListItemSchema.model_validate(movie) for movie in movies]
    total_pages = (total_items + per_page - 1) // per_page
    response = GenreDetailResponseSchema(
        genre_id=genre.id,
        genre_name=genre.name,
        movies=movie_list,
        prev_page=(
            f"/cinema/genres/{genre_id}/?page={page - 1}&per_page={per_page}"
            if page > 1
            else None
        ),
        next_page=(
            f"/cinema/genres/{genre_id}/?page={page + 1}&per_page={per_page}"
            if page < total_pages
            else None
        ),
        total_pages=total_pages,
        total_items=total_items,
    )

    return response


@router.delete(
    "/genres/{genre_id}/",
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
            detail=f"Genre with id {genre_id} not found.",
        )

    await db.delete(db_genre)
    await db.commit()


@router.post(
    "/stars/",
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

    return StarCreateResponseSchema.model_validate(new_star)


@router.patch(
    "/stars/{star_id}/",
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

    return StarUpdateResponseSchema.model_validate(db_star)


@router.get(
    "/stars/",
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

    return StarListResponseSchema(movies=response)


@router.get(
    "/stars/{star_id}/",
    response_model=StarDetailResponseSchema,
    summary="Get detailed information about a star by ID, with a paginated list of movies that belong to it"
    "with the ability to search by name, description, actor, director, filter by year and IMDb "
    "and sort by price, year, votes",
    description="This endpoint retrieves detailed information about a star by ID, along with "
    "a paginated list of movies. It supports searching by name, description, actor, "
    "and director, as well as filtering by year and IMDb rating, and sorting by price, "
    "year, and votes. Clients can specify the page number and the number of items per page"
    " using the 'per_page' parameter. The response includes detailed information "
    "about the genre and the movies that belong to it, as well as the total number of pages "
    "and items, along with links to the previous and next pages if applicable.",
    responses={
        400: {
            "description": "Bad Request - Invalid 'sort_by' value.",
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
    current_user: UserModel = AnyAuthenticatedUser,
    db: AsyncSession = Depends(get_db),
) -> StarDetailResponseSchema:
    """
    Retrieves detailed information about a star by ID, with a paginated list of movies
    that belong to it with the ability to search by name, description, actor, director,
    filter by year and IMDb and sort by price, year, votes.

    Only authenticated users can perform this action.

    This function retrieves detailed information about a star, with a paginated list of movies
    that belong to it with the ability to search by name, description, actor, director, filter
    by year and IMDb and sort by price, year, votes, allowing the client to specify the page number
    and the number of items per page. It calculates the total pages and provides links to the
    previous and next pages when applicable.

    Args:
        star_id (int) The unique identifier of the star.
        page (int) The page number to retrieve (1-based index, must be >= 1).
        per_page (int) The number of items to display per page (must be between 1 and 20).
        name (str) The name of the movie.
        description (str) The description of the movie.
        actor (str) The actor of the movie.
        director (str) The director of the movie.
        year (int) Release year of the movie.
        imdb (float) The imdb score of the movie.
        sort_by (str) The field for sorting by price, year, votes.
        current_user (UserModel): Authenticated user with required permissions.
        db (AsyncSession): The asynchronous database session.

    Return:
        StarDetailResponseSchema: response detailed information about a star by ID,
        with a paginated list of movies that belong to it.

    Raises:
        HTTPException:
            - 400 Invalid input error if invalid input 'sort_by' value.
            - 401 Unauthorized if token has expired or invalid or user does not exist.
            - 403 Forbidden - User does not have enough permissions.
            - 404 Not Found - Star with the given ID was not found.
    """

    stmt = select(GenreModel).where(GenreModel.id == star_id)
    result = await db.execute(stmt)
    star = result.scalars().first()

    if not star:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Star with the given ID was not found.",
        )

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

    count_stmt = select(func.count(MovieModel.id)).where(
        MovieModel.stars.any(StarModel.id == star_id)
    )

    if filter_condition:
        count_stmt = count_stmt.where(*filter_condition)

    total_items = (await db.execute(count_stmt)).scalar() or 0
    allow_sort_field = ("price", "year", "votes")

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

    stmt = select(MovieModel)
    if order_by:
        stmt = stmt.order_by(*order_by)

    if filter_condition:
        stmt = stmt.where(*filter_condition)

    stmt = stmt.options(
        selectinload(MovieModel.stars),
        selectinload(MovieModel.directors),
        selectinload(MovieModel.genres),
    ).where(MovieModel.stars.any(StarModel.id == star_id))

    stmt = stmt.offset(offset).limit(per_page)
    movies = (await db.execute(stmt)).scalars().unique().all()

    movie_list = [MovieListItemSchema.model_validate(movie) for movie in movies]
    total_pages = (total_items + per_page - 1) // per_page
    response = StarDetailResponseSchema(
        star_id=star.id,
        star_name=star.name,
        movies=movie_list,
        prev_page=(
            f"/cinema/stars/{star_id}/?page={page - 1}&per_page={per_page}"
            if page > 1
            else None
        ),
        next_page=(
            f"/cinema/stars/{star_id}/?page={page + 1}&per_page={per_page}"
            if page < total_pages
            else None
        ),
        total_pages=total_pages,
        total_items=total_items,
    )

    return response


@router.delete(
    "/stars/{star_id}/",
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
            detail=f"Star with id {star_id} not found.",
        )

    await db.delete(db_star)
    await db.commit()


@router.post(
    "/movies/",
    response_model=MovieDetailSchema,
    summary="Create a new movie",
    description="This endpoint enables adding movies to the database."
    "It accepts details such as name, year, time, genres, stars, directors, and "
    "other attributes. The associated genres, stars, directors and certification "
    "will be created or linked automatically.",
    responses={
        400: {
            "description": "Invalid input.",
            "content": {
                "application/json": {"example": {"detail": "Invalid input data."}}
            },
        },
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
            "description": "Movie with the same name and date already exists",
            "content": {
                "application/json": {
                    "example": {
                        "detail": "A movie with the name The movei and release year "
                        f"2017 already exists."
                    }
                }
            },
        },
    },
    status_code=201,
)
async def create_movie(
    movie_data: MovieCreateSchema,
    current_user: UserModel = ModeratorOrAdmin,
    db: AsyncSession = Depends(get_db),
) -> MovieDetailSchema:
    """
    Create a new movie.

    Only users with moderator or admin privileges can perform this action.

    This endpoint allows the creation of a new movie with details such as name,
    year, time, genres, stars, directors and other attributes. It automatically
    handles linking or creating related entities.

    Args:
        movie_data (MovieCreateSchema) The data required to create a new movie.
        current_user (UserModel): Authenticated user with required permissions.
        db (AsyncSession): The asynchronous database session.

    Returns:
        MovieDetailSchema: The created movie with all details.

    Raises:
        HTTPException:
        - 400 if input data is invalid (e.g., violating a constraint).
        - 401 Unauthorized if token has expired or invalid or user does not exist.
        - 403 Forbidden - User does not have enough permissions.
        - 409 if a movie with the same name and date already exists.
    """
    existing_stmt = select(MovieModel).where(
        (MovieModel.name == movie_data.name), (MovieModel.year == movie_data.year)
    )
    existing_result = await db.execute(existing_stmt)
    existing_movie = existing_result.scalars().first()

    if existing_movie:
        raise HTTPException(
            status_code=409,
            detail=(
                f"A movie with the name '{movie_data.name}' and release year "
                f"'{movie_data.year}' already exists."
            ),
        )

    try:
        certification_stmt = select(CertificationModel).where(
            CertificationModel.name == movie_data.certification
        )
        certification_result = await db.execute(certification_stmt)
        certification = certification_result.scalars().first()

        if not certification:
            certification = CertificationModel(name=movie_data.certification)
            db.add(certification)
            await db.flush()

        genres = []
        for genre_name in movie_data.genres:
            genre_stmt = select(GenreModel).where(GenreModel.name == genre_name)
            genre_result = await db.execute(genre_stmt)
            genre = genre_result.scalars().first()

            if not genre:
                genre = GenreModel(name=genre_name)
                db.add(genre)
                await db.flush()
            genres.append(genre)

        stars = []
        for star_name in movie_data.stars:
            star_stmt = select(StarModel).where(StarModel.name == star_name)
            star_result = await db.execute(star_stmt)
            star = star_result.scalars().first()

            if not star:
                star = StarModel(name=star_name)
                db.add(star)
                await db.flush()
            stars.append(star)

        directors = []
        for director_name in movie_data.directors:
            director_stmt = select(DirectorModel).where(
                DirectorModel.name == director_name
            )
            director_result = await db.execute(director_stmt)
            director = director_result.scalars().first()

            if not director:
                director = DirectorModel(name=director_name)
                db.add(director)
                await db.flush()
            directors.append(director)

        movie = MovieModel(
            name=movie_data.name,
            year=movie_data.year,
            time=movie_data.time,
            imdb=movie_data.imdb,
            votes=movie_data.votes,
            meta_score=movie_data.meta_score,
            gross=movie_data.gross,
            description=movie_data.description,
            price=movie_data.price,
            certification=certification,
            genres=genres,
            stars=stars,
            directors=directors,
        )

        db.add(movie)
        await db.commit()
        await db.refresh(movie, ["genres", "stars", "directors"])

        return MovieDetailSchema.model_validate(movie)

    except IntegrityError:
        await db.rollback()
        raise HTTPException(status_code=400, detail=f"Invalid input data.")


@router.patch(
    "/movies/{movie_id}/",
    summary="Update a movie by ID",
    description="Update details of a specific movie by its unique ID."
    "This endpoint updates the details of an existing movie. If the movie with "
    "the given ID does not exist, a 404 error is returned.",
    responses={
        200: {
            "description": "Movie updated successfully.",
            "content": {
                "application/json": {
                    "example": {"detail": "Movie updated successfully."}
                }
            },
        },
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
                "application/json": {
                    "example": {"detail": "Movie with the given ID was not found."}
                }
            },
        },
    },
)
async def update_movie(
    movie_id: int,
    movie_data: MovieUpdateSchema,
    current_user: UserModel = ModeratorOrAdmin,
    db: AsyncSession = Depends(get_db),
) -> dict:
    """
    Update a specific movie by its ID.

    Only users with moderator or admin privileges can perform this action.

    This function updates a movie identified by its unique ID.
    If the movie does not exist, a 404 error is raised.

    Args:
        movie_id (int) The unique identifier of the movie to update.
        movie_data (MovieUpdateSchema) The updated data for the movie.
        current_user (UserModel): Authenticated user with required permissions.
        db (AsyncSession): The asynchronous database session.

    Returns:
        None: A response indicating the successful update of the movie.

    Raises:
        HTTPException:
            - 400 if input data is invalid (e.g., violating a constraint).
            - 401 Unauthorized if token has expired or invalid or user does not exist.
            - 403 Forbidden - User does not have enough permissions.
            - 404 No found error if the movie with the given ID is not found.
    """
    stmt = select(MovieModel).where(MovieModel.id == movie_id)
    result = await db.execute(stmt)
    movie = result.scalars().first()

    if not movie:
        raise HTTPException(
            status_code=404, detail="Movie with the given ID was not found."
        )

    for field, value in movie_data.model_dump(exclude_unset=True).items():
        setattr(movie, field, value)

    try:
        await db.commit()
        await db.refresh(movie)
    except IntegrityError:
        await db.rollback()
        raise HTTPException(status_code=400, detail="Invalid input data.")

    return {"detail": "Movie updated successfully."}


@router.get(
    "/movies/",
    response_model=MovieListResponseSchema,
    summary="Get a paginated list of movies with the ability to search by name, "
    "description, actor, director, filter by year and IMDb "
    "and sort by price, year, votes",
    description="This endpoint retrieves a paginated list of movies from the database with "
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
async def get_movie_list(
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
    current_user: UserModel = AnyAuthenticatedUser,
    db: AsyncSession = Depends(get_db),
) -> MovieListResponseSchema:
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
        sort_by (str) The field for sorting by price, year, votes.\
        current_user (UserModel): Authenticated user with required permissions.
        db (AsyncSession): The asynchronous database session.

    Return:
        MovieListResponseSchema: response containing the paginated list of movies and metadata.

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

    count_stmt = select(func.count(MovieModel.id))

    if filter_condition:
        count_stmt = count_stmt.where(*filter_condition)

    total_items = (await db.execute(count_stmt)).scalar() or 0
    allow_sort_field = ("price", "year", "votes")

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

    stmt = select(MovieModel)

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
    response = MovieListResponseSchema(
        movies=movie_list,
        prev_page=(
            f"/cinema/movies/?page={page - 1}&per_page={per_page}" if page > 1 else None
        ),
        next_page=(
            f"/cinema/movies/?page={page + 1}&per_page={per_page}"
            if page < total_pages
            else None
        ),
        total_pages=total_pages,
        total_items=total_items,
    )

    return response


@router.get(
    "/movies/{movie_id}/",
    response_model=MovieDetailSchema,
    summary="Get movie details by ID",
    description="Fetch detailed information about a specific movie by its unique ID. "
    "This endpoint retrieves all available details for the movie, such as "
    "its name, year, time and description. If the movie with the given "
    "ID is not found, a 404 error will be returned.",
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
                "application/json": {
                    "example": {"detail": "Movie with the given ID was not found."}
                }
            },
        },
    },
)
async def get_movie_by_id(
    movie_id: int,
    current_user: UserModel = AnyAuthenticatedUser,
    db: AsyncSession = Depends(get_db),
) -> MovieDetailSchema:
    """
    Retrieve detailed information about a specific movie by its ID.

    Only authenticated users can perform this action.

    This function fetches detailed information about a movie identified by its unique ID.
    If the movie does not exist, a 404 error is returned.

    Args:
        movie_id (int) The unique identifier of the movie to retrieve.
        current_user (UserModel): Authenticated user with required permissions.
        db (AsyncSession): The asynchronous database session.

    Return:
        MovieDetailResponseSchema: The details of the requested movie.

    Raises:
         HTTPException:
            - 401 Unauthorized if token has expired or invalid or user does not exist.
            - 403 Forbidden - User does not have enough permissions.
            - 404 Not found error if the movie with the given ID is not found.
    """
    stmt = (
        select(MovieModel)
        .options(
            joinedload(MovieModel.certification),
            joinedload(MovieModel.genres),
            joinedload(MovieModel.stars),
            joinedload(MovieModel.directors),
        )
        .where(MovieModel.id == movie_id)
    )

    result = await db.execute(stmt)
    movie = result.scalars().first()

    if not movie:
        raise HTTPException(
            status_code=404, detail="Movie with the given ID was not found."
        )

    count_like_stmt = select(func.count()).where(
        MovieReactionModel.movie_id == movie_id,
        MovieReactionModel.value == ReactionEnum.LIKE,
    )
    result = await db.execute(count_like_stmt)
    like_reaction = result.scalar_one() or 0

    count_dislike_stmt = select(func.count()).where(
        MovieReactionModel.movie_id == movie_id,
        MovieReactionModel.value == ReactionEnum.DISLIKE,
    )
    result = await db.execute(count_dislike_stmt)
    dislike_reaction = result.scalar_one() or 0

    avg_rating_stmt = select(func.avg(RatingMovieModel.rating)).where(
        RatingMovieModel.movie_id == movie_id
    )
    result = await db.execute(avg_rating_stmt)
    average_rating = result.scalar_one() or 0

    movie.like_reaction = like_reaction
    movie.dislike_reaction = dislike_reaction
    movie.average_rating = int(average_rating)

    return MovieDetailSchema.model_validate(movie)


@router.delete(
    "/movies/{movie_id}/",
    response_model=MessageSchema,
    summary="Delete a movie by ID",
    description="Delete a specific movie from the database by its unique ID."
    "If the movie exists, it will be deleted. If it does not exist, "
    "a 404 error will be returned.",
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
                "application/json": {
                    "example": {"detail": "Movie with the given ID was not found."}
                }
            },
        },
        500: {
            "description": "Internal Server Error - An error occurred during movie deletion.",
            "content": {
                "application/json": {
                    "example": {"detail": "An error occurred during movie deletion."}
                }
            },
        },
    },
)
async def delete_movie_by_id(
    movie_id: int,
    current_user: UserModel = ModeratorOrAdmin,
    db: AsyncSession = Depends(get_db),
) -> MessageSchema:
    """
    Delete a specific movie by its ID.

    Only users with moderator or admin privileges can perform this action.

    This function deletes a movie identified by its unique ID,
    if the movie exists in any user's cart, it will also be removed from the cart.

    Args:
        movie_id (int) The unique identifier of the movie to delete.
        current_user (UserModel): Authenticated user with required permissions.
        db (AsyncSession): The asynchronous database session.

    Returns:
        MessageSchema:
            - message: Movie deleted successfully. This movie is present in the shopping carts of
        the following users: (list of users emails).
            - message: Movie deleted successfully.

    Raises:
        HTTPException:
            - 401 Unauthorized if token has expired or invalid or user does not exist.
            - 403 Forbidden - User does not have enough permissions.
            - 404 Not found error if the movie with the given ID is not found.
            - 500 Internal Server Error - An error occurred during movie deletion.
    """
    stmt = select(MovieModel).where(MovieModel.id == movie_id)
    result = await db.execute(stmt)
    movie = result.scalars().first()

    if not movie:
        raise HTTPException(
            status_code=404, detail="Movie with the given ID was not found."
        )

    stmt = (
        select(CartItemModel)
        .options(joinedload(CartItemModel.cart).joinedload(CartModel.user))
        .where(CartItemModel.movie_id == movie_id)
    )
    result = await db.execute(stmt)
    cart_items = result.unique().scalars().all()

    affected_users = [cart_item.cart.user.email for cart_item in cart_items]

    try:
        if cart_items:
            stmt = delete(CartItemModel).where(CartItemModel.movie_id == movie_id)
            await db.execute(stmt)
        await db.delete(movie)
        await db.commit()
    except SQLAlchemyError as e:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An error occurred during movie deletion.",
        ) from e

    if affected_users:
        return MessageSchema(
            message=f"Movie deleted successfully. "
            f"This movie is present in the shopping carts of "
            f"the following users: {affected_users}"
        )
    return MessageSchema(message="Movie deleted successfully")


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
        comment_link = f"http://127.0.0.1:8000{settings.API_VERSION_PREFIX}movies/comments/{content_data.parent_id}"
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
        CommentModel.id == comment_id, CommentModel.user_id == current_user.id
    )
    result = await db.execute(stmt)
    comment = result.scalars().first()

    if not comment:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Comment with the given ID was not found.",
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
        CommentModel.id == comment_id, CommentModel.user_id == current_user.id
    )
    result = await db.execute(stmt)
    comment = result.scalars().first()

    if not comment:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Comment with the given ID was not found.",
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
            f"/movies/{movie_id}/comments/?page={page - 1}&per_page={per_page}"
            if page > 1
            else None
        ),
        next_page=(
            f"/movies/{movie_id}/comments/?page={page + 1}&per_page={per_page}"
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

    "Allows an authenticated user to like or dislike a comment that is not their own. "
    "If a reaction already exists and its value equals the requested value, "
    "it will be deleted. Otherwise, it will be updated."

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
            f"http://127.0.0.1:8000{settings.API_VERSION_PREFIX}/comments/{comment.id}"
        )
        background_tasks.add_task(
            email_sender.send_like_comment_email,
            email=user.email,
            comment_link=comment_link,
            sender_user_email=current_user.email,
        )

    return CommentReactionDetailSchema.model_validate(reaction)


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
            "description": "Rating was not found.",
            "content": {
                "application/json": {"example": {"detail": "Rating was not found."}}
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
                - 404 Not Found: If the rating is not found.
                - 500 Internal Server Error: If an error occurs while updating the rating.
    """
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
            "description": "Rating was not found.",
            "content": {
                "application/json": {"example": {"detail": "Rating was not found."}},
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
            - 404 Not Found: If the rating is not found.
    """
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
