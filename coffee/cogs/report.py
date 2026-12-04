import logging
from datetime import UTC, datetime, timedelta

import discord
from discord import app_commands
from discord.ext import commands
from discord.ext.commands import NoPrivateMessage

from coffee import CoffeeFox, async_session
from coffee.db import Guild


async def setup(bot: CoffeeFox):
    await bot.add_cog(Report(bot))


class Report(commands.Cog):
    logger = logging.getLogger("cogs.Report")

    bot: CoffeeFox
    recently_reported_messages: dict[int, datetime]

    report_message_command: app_commands.ContextMenu

    def __init__(self, bot: CoffeeFox):
        super().__init__()

        self.bot = bot
        self.recently_reported_messages = {}

        self.report_message_command = app_commands.ContextMenu(
            name="Report message", callback=self.report_message
        )
        self.report_message_command.guild_only = True
        bot.tree.add_command(self.report_message_command)

    @commands.command(name="report")
    async def report_text(self, ctx: commands.Context, message: str):
        """Send a report to a moderator-only channel.

        :param message: The message moderators will see.
        """
        if not ctx.guild:
            raise NoPrivateMessage()

    async def report_message(
        self, interaction: discord.Interaction, message: discord.Message
    ):
        if not interaction.guild:
            raise NoPrivateMessage()

        reports_channel = await self.report_channel(
            interaction.guild.id, interaction.response.send_message
        )
        if not reports_channel:
            return

        last_reported_at = self.recently_reported_messages.get(message.id, None)
        max_last_reported_at = datetime.now(UTC) - timedelta(minutes=5)
        if last_reported_at and last_reported_at > max_last_reported_at:
            return await self.ack_report(interaction.response.send_message)

        channel = interaction.client.get_partial_messageable(
            reports_channel, guild_id=interaction.guild.id
        )

        embed = discord.Embed(
            colour=discord.Colour.red(),
            timestamp=message.created_at,
            description=message.content or "*(no text content)*",
        ).set_author(name=message.author.display_name, icon_url=message.author.avatar)

        if len(message.attachments) > 0:
            attachments = "\n".join(
                [
                    f"[attachment #{i + 1}]({a.url})"
                    for i, a in enumerate(message.attachments)
                ]
            )
            embed.add_field(name="Attachments", value=attachments, inline=False)

        content = (
            f"<{message.jump_url}>"
            + f"\nReported by {interaction.user.mention} ({interaction.user.name}, {interaction.user.id})"
        )

        try:
            await channel.send(content=content, embeds=[embed])
        except:  # noqa: E722
            return await interaction.response.send_message(
                "There was an error sending your report, sorry :(",
                ephemeral=True,
            )

        self.recently_reported_messages[message.id] = datetime.now(UTC)
        await self.ack_report(interaction.response.send_message)

    async def report_channel(self, guild_id: int, sender) -> int | None:
        async with async_session() as session:
            guild = await Guild.get(session, guild_id)
        if guild.reports_channel:
            return guild.reports_channel
        await sender(
            "Reports are not enabled on this server."
            + " Ask an admin to configure reports or disable this command.",
            ephemeral=True,
        )
        return None

    async def ack_report(self, sender):
        await sender("Your report has been sent!", ephemeral=True)
