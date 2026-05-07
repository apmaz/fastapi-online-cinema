from sqlalchemy import select, func, insert
from src.models.accounts import UserGroupModel, UserGroupEnum


def seed_user_groups(connection) -> None:
    """
    Seed the UserGroupModel table with default user groups if none exist.

    This method checks whether any user groups are already present in the database.
    If no records are found, it inserts all groups defined in the UserGroupEnum.
    After insertion, the changes are flushed to the current transaction.
    """
    count_stmt = select(func.count(UserGroupModel.id))
    result = connection.execute(count_stmt)
    existing_groups = result.scalar()

    if existing_groups == 0:
        groups = [{"name": group.value} for group in UserGroupEnum]
        connection.execute(insert(UserGroupModel).values(groups))
        connection.commit()

        print("User groups seeded successfully.")
