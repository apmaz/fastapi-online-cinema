from src.database.session_postgresql import sync_postgresql_engine
from src.database.seeds.seed import seed_user_groups


def run_seed():
    print("Starting seeding user groups.")

    with sync_postgresql_engine.connect() as connection:
        seed_user_groups(connection)


if __name__ == "__main__":
    run_seed()
