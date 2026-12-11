import logging
from typing import Literal

from environs import env
from marshmallow import validate

env.read_env()


class DatabaseConfig:
    url: str = env.str(
        "DATABASE_URL", validate=validate.Regexp(r"^postgresql\+asyncpg://")
    )
    echo: bool = env.bool("DATABASE_ECHO", False)


class Config:
    token: str = env.str("DISCORD_TOKEN")
    database = DatabaseConfig()

    migrate_online: bool = env.bool("MIGRATE_ONLINE", False)
    """Whether to migrate when the bot starts up. If disabled, run `alembic upgrade head` manually."""

    _log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = env.str(
        "LOG_LEVEL",
        validate=validate.OneOf(["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"]),
        default="INFO",
    )
    """The minimum level of logs to display. Defaults to INFO if not set."""

    use_message_content: bool = env.bool("USE_MESSAGE_CONTENT", True)
    """Whether to enable the message content intent.
    
    If set to False, some functionality will not work."""

    @classmethod
    def log_level(cls) -> int:
        """The minimum level of logs to display. Defaults to INFO if not set."""

        match Config._log_level:
            case "DEBUG":
                return logging.DEBUG
            case "INFO":
                return logging.INFO
            case "WARNING":
                return logging.WARNING
            case "ERROR":
                return logging.ERROR
            case "CRITICAL":
                return logging.CRITICAL

    sync_commands: bool = env.bool("SYNC_COMMANDS", True)
    sync_to_guild_id: int | None = env.int("SYNC_TO_GUILD_ID", default=None)
