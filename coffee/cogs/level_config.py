import io
import json
import logging

import discord
import pydantic
import sqlalchemy as sa
import sqlalchemy.orm as so
from discord import Colour, ui
from discord.ext import commands
from discord.ext.commands import NoPrivateMessage
from sqlalchemy.dialects.postgresql import insert as upsert

from coffee import CoffeeFox, db
from coffee.utils import CoffeeFoxException


async def setup(bot: CoffeeFox):
    await bot.add_cog(LevelConfig(bot))


class LevelConfig(commands.Cog):
    logger = logging.getLogger("cogs.LevelConfig")

    @commands.hybrid_group("level-cfg", fallback="show")
    @commands.guild_only()
    @commands.has_guild_permissions(manage_guild=True)
    async def level_config(self, ctx: commands.Context):
        """Show this server's level configuration."""

        if not ctx.guild:
            raise NoPrivateMessage()
        config = await db.Guild.get(ctx.guild.id)
        await ctx.send(view=GuildConfigView(ctx.guild, config))

    @level_config.command("export")
    async def export(self, ctx: commands.Context):
        """Export this server's level configuration and user levels."""
        await ctx.defer()

        if not ctx.guild:
            raise NoPrivateMessage()

        config = await db.Guild.get(ctx.guild.id)
        config_export = io.BytesIO(
            json.dumps(config.to_json(), indent="  ").encode("utf-8")
        )
        levels = await db.Level.get_leaderboard(ctx.guild.id)
        level_export = io.BytesIO(
            json.dumps([level.to_json() for level in levels], indent="  ").encode(
                "utf-8"
            )
        )

        await ctx.send(
            "Here you go!",
            files=[
                discord.File(level_export, "leaderboard-export.json"),
                discord.File(config_export, "level-config-export.json"),
            ],
        )

    @level_config.command("import-levels")
    async def import_levels(
        self, ctx: commands.Context, export_file: discord.Attachment
    ):
        """Import a leaderboard export, overwriting existing entries.

        Args:
            ctx: The command context.
            export_file: The file to import.
        """
        if not ctx.guild:
            raise NoPrivateMessage()
        await ctx.defer()

        raw_file = await export_file.read()
        file = json.loads(raw_file)

        try:
            export = db.LeaderboardExport(users=file)
        except pydantic.ValidationError as exc:
            raise CoffeeFoxException.from_pydantic_error("Invalid export file.", exc)

        async with db.async_session.begin() as session:
            for l in export.users:
                statement = upsert(db.Level).values(
                    {
                        "user_id": l.user_id,
                        "guild_id": ctx.guild.id,
                        "exp": l.exp,
                        "colour": l.card_color,
                    }
                )
                statement = statement.on_conflict_do_update(
                    index_elements=[db.Level.user_id, db.Level.guild_id],
                    set_={
                        "exp": statement.excluded.exp,
                        "colour": statement.excluded.colour,
                    },
                )

                await session.execute(statement)

        await ctx.send(f"Success! Imported {len(export.users):,d} levels.")

    @level_config.command("import-config")
    async def import_config(
        self, ctx: commands.Context, export_file: discord.Attachment
    ):
        """Import a configuration, overwriting the existing configuration.

        Args:
            ctx: The command context.
            export_file: The file to import.
        """
        if not ctx.guild:
            raise NoPrivateMessage()
        await ctx.defer()

        raw_file = await export_file.read()
        file = json.loads(raw_file)
        try:
            export = db.GuildExport(**file)
        except pydantic.ValidationError as exc:
            raise CoffeeFoxException.from_pydantic_error("Invalid export file.", exc)

        async with db.async_session() as session:
            config = await session.scalar(
                sa.select(db.Guild)
                .where(db.Guild.id == ctx.guild.id)
                .options(so.joinedload(db.Guild.level_rewards))
            )
            if not config:
                raise db.NonInitException("Guild", ctx.guild.id)

            await session.execute(
                sa.delete(db.LevelReward).where(db.LevelReward.guild_id == ctx.guild.id)
            )

            await session.execute(
                sa.insert(db.LevelReward).values(
                    [
                        {"guild_id": ctx.guild.id, "role_id": r.id, "level": r.level}
                        for r in export.level_rewards
                    ]
                )
            )

            config.levels_enabled = export.levels_enabled
            config.blocked_channels = export.blocked_channels
            config.blocked_roles = export.blocked_roles

            await session.commit()

        await ctx.send("Successfully imported server configuration!")


class GuildConfigView(ui.LayoutView):
    def __init__(self, guild: discord.Guild, config: db.Guild):
        super().__init__()

        container = ui.Container(
            ui.TextDisplay(f"**Levels enabled?** {config.levels_enabled}"),
            accent_color=Colour.blurple(),
        )

        if len(config.level_rewards) > 0:
            rewards = "\n".join(
                [
                    f"Level {reward.level}: <@&{reward.role_id}>"
                    for reward in config.level_rewards
                ]
            )
            container.add_item(ui.Separator()).add_item(
                ui.TextDisplay(f"## Level rewards\n{'\n'.join(rewards)}")
            )

        if len(config.blocked_channels) > 0:
            channels = "\n".join(
                [self.get_channel_display(guild, id) for id in config.blocked_channels]
            )
            container.add_item(ui.Separator()).add_item(
                ui.TextDisplay(f"## Blocked channels\n{channels}")
            )

        if len(config.blocked_roles) > 0:
            roles = "\n".join(
                [self.get_role_display(guild, id) for id in config.blocked_roles]
            )
            container.add_item(ui.Separator()).add_item(
                ui.TextDisplay(f"## Blocked roles\n{roles}")
            )

        self.add_item(container)

    @staticmethod
    def get_channel_display(guild: discord.Guild, id: int) -> str:
        channel = guild.get_channel(id)
        if not channel:
            return f"*(unknown channel {id})*"
        if isinstance(channel, discord.CategoryChannel):
            return channel.name
        return channel.mention

    @staticmethod
    def get_role_display(guild: discord.Guild, id: int) -> str:
        role = guild.get_role(id)
        return role.mention if role else f"*(unknown role {id})*"
