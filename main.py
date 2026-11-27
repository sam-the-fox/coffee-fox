import logging
import subprocess

from discord.utils import setup_logging

from coffee.bot import CoffeeFox
from config import Config


def main():
    setup_logging(level=Config.log_level())

    logger = logging.getLogger("main")
    if Config.migrate_online:
        logger.info("Running migrations")
        subprocess.run(["alembic", "upgrade", "head"], check=True)

    bot = CoffeeFox()
    bot.run(Config.token)


if __name__ == "__main__":
    main()
