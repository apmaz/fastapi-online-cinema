import asyncio

from src.database.session_postgresql import (
    AsyncPostgresqlSessionLocal,
)
from src.database.seeds.seed import (
    seed_user_groups,
    seed_users,
    seed_movies
)


async def run_seed():
    async with AsyncPostgresqlSessionLocal() as db_session:
        await seed_user_groups(db_session)
        await seed_users(db_session)
        await seed_movies(db_session)


if __name__ == "__main__":
    asyncio.run(run_seed())
