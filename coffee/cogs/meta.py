import os
import platform
from datetime import UTC, datetime

import discord
import psutil
from discord.ext import commands
from humanize import precisedelta
from humanize.filesize import naturalsize

from coffee import CoffeeFox, __version__


async def setup(bot: CoffeeFox):
    await bot.add_cog(Meta(bot))


class Meta(commands.Cog):
    startup: datetime
    bot: CoffeeFox

    def __init__(self, bot: CoffeeFox):
        super().__init__()
        self.startup = datetime.now(UTC)
        self.bot = bot

    @commands.hybrid_group("coffee-fox", fallback="fox")
    async def meta(self, ctx: commands.Context):
        """The coffee fox in question"""

        file = discord.File(
            os.path.join(os.getcwd(), "assets", "neofox_cofe.png"),
            filename="neofox_cofe.png",
            description="Vector art of a simple orange fox, floating in a cup of coffee.",
        )

        embed = discord.Embed(colour=0xF7965B)
        embed.set_image(url="attachment://neofox_cofe.png")

        await ctx.send(embeds=[embed], files=[file])

    @meta.command("about")
    async def about(self, ctx: commands.Context):
        """Information about coffee fox."""
        start = datetime.now(UTC)
        await ctx.defer()
        api_latency = datetime.now(UTC) - start

        process = psutil.Process(os.getpid())
        memory_usage: int = process.memory_info().rss

        embed = discord.Embed(colour=discord.Colour.blurple())
        embed.add_field(
            name="Latency",
            value=f"API: {api_latency.total_seconds() * 1000:.2f}ms | Gateway: {self.bot.latency * 1000:.2f}ms",
            inline=False,
        )
        embed.add_field(name="Bot version", value=__version__)
        embed.add_field(name="Python version", value=platform.python_version())
        embed.add_field(
            name="Platform",
            value=f"{platform.system()} on {platform.machine()}",
        )
        embed.add_field(name="discord.py version", value=discord.__version__)
        embed.add_field(name="Memory usage", value=naturalsize(memory_usage))
        embed.add_field(
            name="Uptime",
            value=f"{precisedelta(self.startup - datetime.now(UTC))}\n"
            + f"since {discord.utils.format_dt(self.startup)}",
        )
        embed.add_field(
            name="Source code",
            value="https://code.vulpine.solutions/sam/coffee-fox",
            inline=False,
        )

        await ctx.send(embeds=[embed])
