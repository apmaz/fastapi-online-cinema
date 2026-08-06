import pytest

from sqlalchemy import select
from src.models import UserGroupModel, UserGroupEnum, UserModel


@pytest.mark.asyncio
async def test_moderator_cannot_get_user_profile_as_admin_returns_403(
    client, db_session, jwt_manager, seed_user_groups
):
    """
    Verify that a moderator cannot access the endpoint.
    """
    stmt = select(UserGroupModel).where(UserGroupModel.name == UserGroupEnum.MODERATOR)
    result = await db_session.execute(stmt)
    moderator_group = result.scalars().first()
    assert moderator_group is not None, "Default moderator group should exist."

    moderator = UserModel.create(
        email="testuser@example.com",
        raw_password="StrongPassword123!",
        group_id=moderator_group.id,
    )
    moderator.is_active = True
    db_session.add(moderator)
    await db_session.commit()

    access_token = jwt_manager.create_access_token({"user_id": moderator.id})
    response = await client.get(
        "/api/v1/cinema/profiles/1/admin/",
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert response.status_code == 403, "Moderator user should receive 403 Forbidden."


@pytest.mark.asyncio
async def test_moderator_cannot_update_user_profile_as_admin_returns_403(
    client, db_session, jwt_manager, seed_user_groups
):
    """
    Verify that a moderator cannot access the endpoint.
    """
    stmt = select(UserGroupModel).where(UserGroupModel.name == UserGroupEnum.MODERATOR)
    result = await db_session.execute(stmt)
    moderator_group = result.scalars().first()
    assert moderator_group is not None, "Default moderator group should exist."

    moderator = UserModel.create(
        email="testuser@example.com",
        raw_password="StrongPassword123!",
        group_id=moderator_group.id,
    )
    moderator.is_active = True
    db_session.add(moderator)
    await db_session.commit()

    access_token = jwt_manager.create_access_token({"user_id": moderator.id})
    response = await client.patch(
        "/api/v1/cinema/profiles/1/admin/",
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert response.status_code == 403, "Moderator user should receive 403 Forbidden."
