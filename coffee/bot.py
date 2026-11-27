import logging
from typing import override
from uuid import uuid4

import discord
import sqlalchemy as sa
from discord import ui
from discord.ext import commands

from coffee.db import Guild, async_session
from config import Config


class CoffeeFox(commands.Bot):
    intents = discord.Intents(guilds=True, guild_messages=True)
    logger = logging.getLogger("CoffeeFox")
    extensions = ["coffee.cogs.level", "coffee.cogs.level_config"]  # noqa: RUF012

    def __init__(self):
        super().__init__(
            commands.when_mentioned,
            intents=self.intents,
            description="coffee fox",
            allowed_mentions=discord.AllowedMentions(
                everyone=False, users=False, roles=False, replied_user=False
            ),
        )

    @override
    async def setup_hook(self):
        for ext in self.extensions:
            self.logger.info("Loading extension %s", ext)
            await self.load_extension(ext)

        if Config.sync_commands:
            if Config.sync_to_guild_id is not None:
                self.logger.info(
                    "Syncing commands to guild with ID %d", Config.sync_to_guild_id
                )
                guild = discord.Object(Config.sync_to_guild_id)
                self.tree.copy_global_to(guild=guild)
                await self.tree.sync(guild=guild)
            else:
                self.logger.info("Syncing commands with Discord globally")
                await self.tree.sync()

    async def on_guild_join(self, guild: discord.Guild):
        await self._on_guild(guild)

    async def on_guild_available(self, guild: discord.Guild):
        await self._on_guild(guild)

    async def on_command_error(self, ctx: commands.Context, exc: commands.CommandError):
        if isinstance(exc, CoffeeFoxException):
            return await ctx.send(
                view=_ExpectedExceptionView(
                    exc.message,
                    is_user_error=exc.is_user_error,
                )
            )
        elif isinstance(exc, commands.NoPrivateMessage):
            return await ctx.send(
                view=_ExpectedExceptionView(
                    "This command can only be used in servers.",
                    is_user_error=False,
                )
            )
        elif isinstance(exc, commands.CommandNotFound):
            return await ctx.send(view=_ExpectedExceptionView("That is not a command."))
        elif isinstance(exc, (commands.UserInputError, commands.BadArgument)):
            return await ctx.send(
                view=_ExpectedExceptionView(
                    "...but we don't have any extra information. Sorry :("
                )
            )

        error_id = str(uuid4()).replace("-", "")

        self.logger.error(
            "[ERROR ID: %s] Exception in command %s",
            error_id,
            ctx.command,
            exc_info=exc,
        )

        await ctx.send(
            view=_ExpectedExceptionView(
                "If you report this to the developer, please give them the error ID!",
                error_id=error_id,
                is_user_error=False,
            )
        )

    async def _on_guild(self, guild: discord.Guild):
        async with async_session() as session:
            q = sa.select(sa.select(Guild).where(Guild.id == guild.id).exists())
            exists = await session.scalar(q)
            if exists:
                return

            self.logger.info(
                "Guild %s/%d is not in the database, adding a base config for it.",
                guild.name,
                guild.id,
            )
            session.add(Guild(id=guild.id))
            await session.commit()


class CoffeeFoxException(commands.CommandError):
    message: str
    is_user_error: bool

    def __init__(self, message: str, is_user_error: bool):
        super().__init__(message)
        self.message = message
        self.is_user_error = is_user_error


class _ExpectedExceptionView(ui.LayoutView):
    def __init__(
        self,
        message: str,
        error_id: str | None = None,
        is_user_error: bool = True,
    ):
        super().__init__()

        title = (
            "There was an error in your input" if is_user_error else "An error occurred"
        )

        self.add_item(
            ui.Container(
                ui.TextDisplay(f"## {title}\n{message}"),
                accent_colour=discord.Colour.red(),
            )
        )

        if error_id:
            self.add_item(ui.TextDisplay(f"-# Error ID: `{error_id}`"))
