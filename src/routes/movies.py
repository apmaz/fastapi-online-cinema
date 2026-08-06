from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.security import HTTPBearer
from sqlalchemy import select, func, delete
from sqlalchemy.exc import SQLAlchemyError, IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload, selectinload
from starlette import status

from src.config import get_settings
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
    RatingMovieModel,
    CartModel,
    CartItemModel,
)

from src.database.session_sqlite import get_sqlite_db as get_db
from src.schemas import (
    MovieCreateSchema,
    MovieUpdateSchema,
    MovieDetailSchema,
    MovieListResponseSchema,
    MovieListItemSchema,
    MessageSchema,
)

settings = get_settings()

router = APIRouter()
oauth2_scheme = HTTPBearer()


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
