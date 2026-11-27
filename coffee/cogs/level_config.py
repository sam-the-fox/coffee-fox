import json
import logging

import discord
from discord import Colour, ui
from discord.ext import commands
from discord.ext.commands import NoPrivateMessage
from sqlalchemy.dialects.postgresql import insert as upsert

from coffee import CoffeeFox, CoffeeFoxException, async_session
from coffee.db import Guild, Level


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
        config = await Guild.get(ctx.guild.id)
        await ctx.send(view=GuildConfigView(ctx.guild, config))

    @commands.hybrid_command("export")
    async def export(self, ctx: commands.Context):
        """Export this server's level configuration and user levels."""

        if not ctx.guild:
            raise NoPrivateMessage()

        config = await Guild.get(ctx.guild.id)
        config_export = json.dumps(config, indent="  ")
        levels = await Level.get_leaderboard(ctx.guild.id)
        level_export = json.dumps([level.to_json() for level in levels], indent="  ")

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
            export-file: The file to import.
        """
        if not ctx.guild:
            raise NoPrivateMessage()
        await ctx.defer()

        raw_file = await export_file.read()
        file = json.loads(raw_file)
        if not isinstance(file, list):
            raise CoffeeFoxException("Invalid export file.")

        levels = []
        for idx, e in enumerate(file):
            level = Level.from_json(ctx.guild.id, e)
            if not level:
                raise CoffeeFoxException(
                    f"Invalid export file: invalid member at index {idx}"
                )
            levels.append(level)

        async with async_session.begin() as session:
            for l in levels:
                statement = upsert(Level).values(
                    {
                        "user_id": l.user_id,
                        "guild_id": ctx.guild.id,
                        "exp": l.exp,
                        "colour": l.colour,
                    }
                )
                statement = statement.on_conflict_do_update(
                    index_elements=[Level.user_id, Level.guild_id],
                    set_={
                        "exp": statement.excluded.exp,
                        "colour": statement.excluded.colour,
                    },
                )

                await session.execute(statement)

        await ctx.send(f"Success! Imported {len(levels):,d} levels.")


class GuildConfigView(ui.LayoutView):
    def __init__(self, guild: discord.Guild, config: Guild):
        super().__init__()

        container = ui.Container(
            ui.TextDisplay(f"**Levels enabled?** {config.levels_enabled}"),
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

        self.add_item(ui.Container(accent_colour=Colour.blurple()))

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
