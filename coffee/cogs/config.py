import io
import json
import logging

import discord
import pydantic
import sqlalchemy as sa
import sqlalchemy.orm as so
from discord import app_commands, ui
from discord.ext import commands
from discord.ext.commands import NoPrivateMessage

from coffee import CoffeeFox, async_session
from coffee.db import Guild, GuildExport, LevelReward, NonInitException
from coffee.utils import CoffeeFoxException, yes_no


async def setup(bot: CoffeeFox):
    await bot.add_cog(ConfigCommands(bot))


class ConfigCommands(commands.Cog):
    logger = logging.getLogger("cogs.ConfigCommands")

    @commands.hybrid_group("config", fallback="show")
    @app_commands.default_permissions(manage_guild=True)
    async def config(self, ctx: commands.Context):
        """Show this server's configuration."""

        if not ctx.guild:
            raise NoPrivateMessage()
        async with async_session() as session:
            config = await Guild.get(session, ctx.guild.id)
        await ctx.send(view=_GuildConfigView(ctx.guild, config))

    @config.command("reports")
    async def reports(
        self,
        ctx: commands.Context,
        channel: discord.TextChannel | None,
    ):
        """Set the reports channel for this server.

        :param channel: The channel to send reports to. If not set, disable reports.
        """
        if not ctx.guild:
            raise NoPrivateMessage()

        async with async_session() as session:
            config = await Guild.get(session, ctx.guild.id)

            if config.reports_channel and not channel:
                disable = await yes_no(
                    ctx,
                    "Are you sure you want to disable reports?",
                    yes_is_dangerous=True,
                )
                if not disable:
                    return await ctx.send(
                        f"Cancelled. Reports are still being sent to <#{config.reports_channel}>."
                    )

                config.reports_channel = None
                await session.commit()
                return await ctx.send(
                    "Reports have been disabled.\n"
                    + "**If the `/report` command is currently enabled, disable it in Discord's settings.**"
                )
            elif not channel:
                return await ctx.send(
                    "Reports are currently disabled. To enable them, rerun this command with a channel."
                )

            config.reports_channel = channel.id
            await session.commit()

            await ctx.send(
                f"Success! Reports will now be sent to {channel.mention}.\n"
                + "**If the `/report` command is currently disabled, enable it in Discord's settings.**"
            )

    @config.command("export")
    async def export(self, ctx: commands.Context):
        """Export this server's configuration."""
        await ctx.defer()

        if not ctx.guild:
            raise NoPrivateMessage()

        async with async_session() as session:
            config = await Guild.get(session, ctx.guild.id)
        config_export = io.BytesIO(
            json.dumps(config.to_json(), indent="  ").encode("utf-8")
        )

        await ctx.send(
            "Here you go!",
            files=[discord.File(config_export, "config-export.json")],
        )

    @config.command("import")
    @app_commands.rename(export_file="export-file")
    async def import_config(
        self, ctx: commands.Context, export_file: discord.Attachment
    ):
        """Import a configuration, overwriting the existing configuration.

        :param export_file: The file to import.
        """
        if not ctx.guild:
            raise NoPrivateMessage()
        await ctx.defer()

        raw_file = await export_file.read()
        file = json.loads(raw_file)
        try:
            export = GuildExport(**file)
        except pydantic.ValidationError as exc:
            raise CoffeeFoxException.from_pydantic_error("Invalid export file.", exc)

        async with async_session() as session:
            config = await session.scalar(
                sa.select(Guild)
                .where(Guild.id == ctx.guild.id)
                .options(so.joinedload(Guild.level_rewards))
            )
            if not config:
                raise NonInitException("Guild", ctx.guild.id)

            await session.execute(
                sa.delete(LevelReward).where(LevelReward.guild_id == ctx.guild.id)
            )

            await session.execute(
                sa.insert(LevelReward).values(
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


class _GuildConfigView(ui.LayoutView):
    def __init__(self, guild: discord.Guild, config: Guild):
        super().__init__()

        container = ui.Container(
            ui.TextDisplay(
                f"**Reports enabled?** {config.reports_channel is not None}"
            ),
            accent_color=discord.Colour.blurple(),
        )

        if config.reports_channel:
            container.add_item(
                ui.TextDisplay(f"**Reports channel:** <#{config.reports_channel}>")
            )

        self.add_item(container)
