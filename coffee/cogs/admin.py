import asyncio

import discord
from discord import ui
from discord.ext import commands

from coffee import CoffeeFox
from coffee.utils import CoffeeFoxException


async def setup(bot: CoffeeFox):
    await bot.add_cog(Admin(bot))


class Admin(commands.Cog):
    bot: CoffeeFox

    def __init__(self, bot: CoffeeFox):
        self.bot = bot

    @commands.group(invoke_without_command=True)
    @commands.is_owner()
    async def admin(self, ctx: commands.Context):
        """Shows the current global configuration."""
        await ctx.send(view=ConfigView(self.bot))

    @admin.command()
    @commands.is_owner()
    async def status(self, ctx: commands.Context, status: discord.Status):
        """Set the bot's status.

        :param status: The status to use (online, idle, dnd).
        """
        await self.bot.update_config(status=status)
        await self._update_status(ctx, "status")

    @admin.command()
    @commands.is_owner()
    async def activity(self, ctx: commands.Context, activity: str):
        """Set the bot's activity.

        :param activity: The activity to use, maximum 500 characters.
        """
        if len(activity) > 500:
            raise CoffeeFoxException("Activity must be 500 characters or shorter.")

        await self.bot.update_config(activity=activity)
        await self._update_status(ctx, "activity")

    async def _update_status(self, ctx: commands.Context, *changed: str):
        await asyncio.gather(
            self.bot.change_presence(
                activity=discord.CustomActivity(self.bot.config.activity),
                status=self.bot.config.status,
            ),
            ctx.send(view=ConfigView(self.bot, *changed)),
        )


class ConfigView(ui.LayoutView):
    def __init__(self, bot: CoffeeFox, *changed: str):
        super().__init__()

        config = bot.config
        container = ui.Container(
            ui.TextDisplay("### Bot configuration"),
            accent_colour=discord.Colour.blurple(),
        )

        for key, value in config.__dict__.items():
            # no db-internal keys tyvm
            if key in ("id", "_sa_instance_state"):
                continue

            text = f"**{key}**: {value}"
            if key in changed:
                text = f"🔹 {text}"
            container.add_item(ui.TextDisplay(text))

        self.add_item(container)
