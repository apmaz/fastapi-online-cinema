from src.config.settings import BaseAppSettings, get_settings

from src.config.dependencies import (
    get_accounts_email_notificator,
    get_jwt_auth_manager,
    require_role,
)
