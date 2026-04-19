from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy import select, func
from sqlalchemy.exc import SQLAlchemyError, IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload, selectinload
from starlette import status

from config import get_jwt_auth_manager
from exceptions import BaseSecurityError
from models import UserModel
from security.interfaces import JWTAuthManagerInterface
from src.models.movies import (
    GenreModel,
    StarModel,
    DirectorModel,
    CertificationModel,
    MovieModel,
    ReactionModel,
    ReactionEnum,
)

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
    MovieCreateSchema,
    MovieUpdateSchema,
    MovieDetailSchema,
    MovieListResponseSchema,
    MovieListItemSchema,
    ReactionDetailSchema,
)

router = APIRouter()
oauth2_scheme = HTTPBearer()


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
) -> GenreCreateResponseSchema:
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

    return GenreCreateResponseSchema.model_validate(new_genre)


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
) -> GenreUpdateResponseSchema:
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

    return GenreUpdateResponseSchema.model_validate(db_genre)


@router.get(
    "/genres/",
    response_model=GenreListResponseSchema,
    summary="Get a list of genres.",
    description="Returns a list of genres.",
)
async def get_genre_list(db: AsyncSession = Depends(get_db)) -> GenreListResponseSchema:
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
async def get_genre_by_id(
    genre_id: int, db: AsyncSession = Depends(get_db)
) -> GenreDetailSchema:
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

    return GenreDetailSchema.model_validate(db_genre)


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
async def delete_genre_by_id(genre_id: int, db: AsyncSession = Depends(get_db)) -> None:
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
) -> StarCreateResponseSchema:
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

    return StarCreateResponseSchema.model_validate(new_star)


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
) -> StarUpdateResponseSchema:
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

    return StarUpdateResponseSchema.model_validate(db_star)


@router.get(
    "/stars/",
    response_model=StarListResponseSchema,
    summary="Get a list of stars.",
    description="Returns a list of stars.",
)
async def get_stars_list(db: AsyncSession = Depends(get_db)) -> StarListResponseSchema:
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
async def get_star_by_id(
    star_id: int, db: AsyncSession = Depends(get_db)
) -> StarDetailSchema:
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

    return StarDetailSchema.model_validate(db_star)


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
async def delete_star_by_id(star_id: int, db: AsyncSession = Depends(get_db)) -> None:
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


@router.post(
    "/movies/",
    response_model=MovieDetailSchema,
    summary="Add a new movie",
    description="This endpoint enables adding movies to the database."
    "It accepts details such as name, year, time, genres, stars, directors, and "
    "other attributes. The associated genres, stars, directors and certification "
    "will be created or linked automatically.",
    responses={
        201: {
            "description": "Movie created successfully.",
        },
        400: {
            "description": "Invalid input.",
            "content": {
                "application/json": {"example": {"detail": "Invalid input data."}}
            },
        },
    },
    status_code=201,
)
async def create_movie(
    movie_data: MovieCreateSchema, db: AsyncSession = Depends(get_db)
) -> MovieDetailSchema:
    """
    Add a new movie to the database.

    This endpoint allows the creation of a new movie with details such as name,
    year, time, genres, stars, directors and other attributes. It automatically
    handles linking or creating related entities.

    Args:
        movie_data (MovieCreateSchema) The data required to create a new movie.
        db (AsyncSession): The asynchronous database session.

    Returns:
        MovieDetailSchema: The created movie with all details.

    Raises:
        HTTPException:
        - 409 if a movie with the same name and date already exists.
        - 400 if input data is invalid (e.g., violating a constraint).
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
        raise HTTPException(status_code=400, detail="Invalid input data.")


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
    db: AsyncSession = Depends(get_db),
):
    """
    Update a specific movie by its ID.

    This function updates a movie identified by its unique ID.
    If the movie does not exist, a 404 error is raised.

    Args:
        movie_id (int) The unique identifier of the movie to update.
        movie_data (MovieUpdateSchema) The updated data for the movie.
        db (AsyncSession): The asynchronous database session.

    Returns:
        None: A response indicating the successful update of the movie.

    Raises:
        HTTPException: Raises a 404 error if the movie with the given ID is not found.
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
        404: {
            "description": "No movies found.",
            "content": {
                "application/json": {"example": {"detail": "No movies found."}}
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
    db: AsyncSession = Depends(get_db),
) -> MovieListResponseSchema:
    """
    Fetch a paginated list of movies from the database (asynchronously)
    with the ability to search by name, description, actor, director,
    filter by year and IMDb and sort by price, year, votes.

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

    Return:
        MovieListResponseSchema: response containing the paginated list of movies and metadata.

    Raises:
        HTTPException: Raises a 400 error if invalid input 'sort_by' value.
        HTTPException: Raises a 404 error if no movies are found for the requested page.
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
        filter_condition.append(MovieModel.imdb == imdb)

    count_stmt = select(func.count(MovieModel.id))

    if filter_condition is not None:
        count_stmt = count_stmt.where(*filter_condition)

    total_items = (await db.execute(count_stmt)).scalar() or 0

    if total_items == 0:
        raise HTTPException(status_code=404, detail="No movies found.")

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

    if filter_condition is not None:
        stmt = stmt.where(*filter_condition)

    stmt = stmt.options(
        selectinload(MovieModel.stars),
        selectinload(MovieModel.directors),
    )

    stmt = stmt.offset(offset).limit(per_page)

    movies = (await db.execute(stmt)).scalars().unique().all()

    if not movies:
        raise HTTPException(status_code=404, detail="No movies found.")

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
        404: {
            "description": "Movie not found.",
            "content": {
                "application/json": {
                    "example": {"detail": "Movie with the given ID was not found."}
                }
            },
        }
    },
)
async def get_movie_by_id(
    movie_id: int,
    db: AsyncSession = Depends(get_db),
) -> MovieDetailSchema:
    """
    Retrieve detailed information about a specific movie by its ID.

    This function fetches detailed information about a movie identified by its unique ID.
    If the movie does not exist, a 404 error is returned.

    Args:
        movie_id (int) The unique identifier of the movie to retrieve.
        db (AsyncSession): The asynchronous database session.

    Return:
        MovieDetailResponseSchema: The details of the requested movie.

    Raises:
         HTTPException: Raises a 404 error if the movie with the given ID is not found.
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

    return MovieDetailSchema.model_validate(movie)


@router.delete(
    "/movies/{movie_id}/",
    summary="Delete a movie by ID",
    description="Delete a specific movie from the database by its unique ID."
    "If the movie exists, it will be deleted. If it does not exist, "
    "a 404 error will be returned.",
    responses={
        204: {"description": "Movie deleted successfully."},
        404: {
            "description": "Movie not found.",
            "content": {
                "application/json": {
                    "example": {"detail": "Movie with the given ID was not found."}
                }
            },
        },
    },
    status_code=204,
)
async def delete_movie_by_id(
    movie_id: int,
    db: AsyncSession = Depends(get_db),
):
    """
    Delete a specific movie by its ID.

    This function deletes a movie identified by its unique ID.
    If the movie does not exist, a 404 error is raised.

    Args:
        movie_id (int) The unique identifier of the movie to delete.
        db (AsyncSession): The asynchronous database session.

    Return:
        None: A response indicating the successful deletion of the movie.

    Raises:
        HTTPException: Raises a 404 error if the movie with the given ID is not found.
    """
    stmt = select(MovieModel).where(MovieModel.id == movie_id)
    result = await db.execute(stmt)
    movie = result.scalars().first()

    if not movie:
        raise HTTPException(
            status_code=404, detail="Movie with the given ID was not found."
        )

    await db.delete(movie)
    await db.commit()

    return {"detail": "Movie deleted successfully."}


@router.post(
    "/movies/{movie_id}/reaction/",
    response_model=ReactionDetailSchema,
    summary="Create or update a movie reaction",
    description=(
        "Allows an authenticated user to like or dislike a movie. "
        "If a reaction already exists, it will be updated."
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
    auth: HTTPAuthorizationCredentials = Depends(oauth2_scheme),
    jwt_manager: JWTAuthManagerInterface = Depends(get_jwt_auth_manager),
    db: AsyncSession = Depends(get_db),
):
    """
    Create or update a reaction for movie.

    Allows an authenticated user to like or dislike a movie. "
    "If a reaction already exists, it will be updated."

    Args:
        movie_id (int) The unique identifier of the movie.
        reaction_value (ReactionEnum) The reaction value ("like" or "dislike").
        auth (HTTPAuthorizationCredentials): Authorization credentials extracted from the Authorization header
        using the OAuth2 scheme. Contains the Bearer access token.
        db (AsyncSession): The asynchronous database session.
        jwt_manager (JWTAuthManagerInterface): The JWT authentication manager.

    Returns:
        ReactionDetailSchema: The details of the reaction.

    Raises:
         HTTPException:
         - 401 Unauthorized if token has expired or invalid or user does not exist.
         - 404 Not Found if the movie with the given ID is not found.
        - 500 Internal Server Error - An error occurred during reaction creating.
    """
    token = auth.credentials

    try:
        decoded_token = jwt_manager.decode_access_token(token)
        user_id = decoded_token.get("user_id")
    except BaseSecurityError as error:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=str(error))

    stmt = select(UserModel).where(UserModel.id == user_id)
    result = await db.execute(stmt)
    existing_user = result.scalars().first()

    if not existing_user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="User does not exist."
        )

    stmt = select(MovieModel).where(MovieModel.id == movie_id)
    result = await db.execute(stmt)
    existing_movie = result.scalars().first()

    if not existing_movie:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Movie with the given ID was not found.",
        )
    stmt = select(ReactionModel).where(
        (ReactionModel.user_id == user_id), (ReactionModel.movie_id == movie_id)
    )
    result = await db.execute(stmt)
    reaction = result.scalars().first()

    try:
        if reaction:
            reaction.value = reaction_value
        else:
            reaction = ReactionModel(
                movie_id=movie_id, user_id=user_id, value=reaction_value
            )
        db.add(reaction)
        await db.commit()
        await db.refresh(reaction)
    except SQLAlchemyError as e:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An error occurred during reaction creating.",
        ) from e

    return ReactionDetailSchema.model_validate(reaction)
