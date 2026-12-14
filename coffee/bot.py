import logging
from typing import ClassVar, override
from uuid import uuid4

import discord
import sqlalchemy as sa
from discord import ui
from discord.ext import commands

from coffee.db import DatabaseConfig, Guild, async_session
from coffee.utils import CoffeeFoxException, PluralKitAPI
from config import Config


class CoffeeFox(commands.Bot):
    _extensions: ClassVar[list[str]] = [
        "coffee.cogs.admin",
        "coffee.cogs.carl_interop",
        "coffee.cogs.config",
        "coffee.cogs.info",
        "coffee.cogs.level",
        "coffee.cogs.level_config",
        "coffee.cogs.meta",
        "coffee.cogs.mod_log",
        "coffee.cogs.report",
    ]

    intents = discord.Intents(
        guilds=True,
        guild_messages=True,
        dm_messages=True,
        message_content=True,
        emojis_and_stickers=True,
    )
    logger = logging.getLogger("CoffeeFox")
    pk: PluralKitAPI
    config: DatabaseConfig

    def __init__(self):
        if not Config.use_message_content:
            self.logger.warning(
                "Message content intent is DISABLED. Some functionality won't work."
            )
            self.intents.message_content = False

        super().__init__(
            command_prefix=CoffeeFox._get_prefix,
            strip_after_prefix=True,
            intents=self.intents,
            description="coffee fox",
            allowed_mentions=discord.AllowedMentions(
                everyone=False, users=False, roles=False, replied_user=False
            ),
        )

        self.pk = PluralKitAPI()

    @staticmethod
    def _get_prefix(bot: commands.Bot, message: discord.Message) -> list[str]:
        if not message.guild:
            return commands.when_mentioned_or("")(bot, message)
        return commands.when_mentioned(bot, message)

    @override
    async def setup_hook(self):
        self.config = await DatabaseConfig.get()
        self.status = self.config.status
        self.activity = discord.CustomActivity(name=self.config.activity)

        for ext in self._extensions:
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

    async def update_config(self, **kwargs):
        self.config = await DatabaseConfig.update(**kwargs)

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
            if ctx.guild:
                return await ctx.send(
                    view=_ExpectedExceptionView("That is not a command.")
                )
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

    @override
    async def on_message(self, message: discord.Message):
        # Only run text commands if the user is an administrator or the command is being used in DMs.
        if (
            isinstance(message.author, discord.Member)
            and message.author.guild_permissions.administrator
        ) or isinstance(message.channel, discord.DMChannel):
            await self.process_commands(message)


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
