import logging
import random
from datetime import UTC, datetime, timedelta

import discord
from discord import ui
from discord.ext import commands
from discord.ext.commands import NoPrivateMessage
from numerize.numerize import numerize

from coffee import CoffeeFox, async_session
from coffee.db import Guild, Level
from coffee.utils import PaginateView, level_to_exp


async def setup(bot: CoffeeFox):
    await bot.add_cog(Levels(bot))


class Levels(commands.Cog):
    logger = logging.getLogger("cogs.Levels")

    @commands.hybrid_group("level", fallback="show")
    @commands.guild_only()
    async def show_level(
        self, ctx: commands.Context, user: discord.User | discord.Member | None
    ):
        """Show your or another user's level card.

        Args:
            ctx: The command context.
            user: The user to look up, or yourself if left blank.
        """
        if not ctx.guild:
            raise NoPrivateMessage()
        user = user or ctx.author

        async with async_session() as session:
            level = await Level.get_user(session, user.id, ctx.guild.id)
            rank = await Level.get_leaderboard_pos(session, user.id, ctx.guild.id)

        await ctx.send(view=LevelCardView(user, rank, level))

    @show_level.command(name="leaderboard")
    @commands.guild_only()
    async def show_leaderboard(self, ctx: commands.Context):
        """Get this server's leaderboard."""
        if not ctx.guild:
            raise NoPrivateMessage()

        levels = await Level.get_leaderboard(ctx.guild.id)
        view = PaginateView[Level](
            title=f"Leaderboard for {ctx.guild.name}",
            data=levels,
            transformer=lambda i, l: (
                f"{i + 1}. <@{l.user_id}>: `{l.exp:,d}` XP, level `{l.level}`"
            ),
            user=ctx.author,
        )
        await ctx.send(view=view)

    @commands.Cog.listener()
    async def on_message(self, msg: discord.Message):
        if (
            msg.author.bot
            or not msg.guild
            or not isinstance(msg.author, discord.Member)
        ):
            return

        async with async_session() as session:
            config = await Guild.get(session, msg.guild.id)
        if not config.levels_enabled:
            return

        channel_id = msg.channel.id
        category_id: int | None = None
        if isinstance(msg.channel, discord.Thread):
            channel_id = msg.channel.parent_id
            category_id = msg.channel.parent.category_id  # ty: ignore[missing-union-attribute]

        if (
            channel_id in config.blocked_channels
            or category_id in config.blocked_channels
        ):
            return

        for role in msg.author.roles:
            if role.id in config.blocked_roles:
                return

        async with async_session() as session:
            level = await Level.get_user(session, msg.author.id, msg.guild.id)
            if not self.can_gain_levels(level):
                return

            prev_level = level.level
            level.exp += 15 + random.randint(0, 11)
            current_level = level.level
            await session.commit()

        if current_level <= prev_level:
            return

        reward = next(
            (r for r in config.level_rewards if r.level == current_level), None
        )
        if not reward:
            return
        if reward.role_id in [r.id for r in msg.author.roles]:
            return

        role = discord.Object(reward.role_id)
        try:
            await msg.author.add_roles(
                role, reason=f"Adding reward for reaching level {current_level}"
            )
        except discord.Forbidden:
            return

        try:
            await msg.author.send(
                f"Hey, {msg.author.global_name}! Congratulations on hitting level {current_level} in {msg.guild.name}! "
                + "Hope you enjoy your new server privileges, and hey, thanks for being here 💚"
            )
        except discord.Forbidden:
            return

    @classmethod
    def can_gain_levels(cls, level: Level):
        if level.blocked_until and level.blocked_until > datetime.now(UTC):
            cls.logger.debug(
                "User %d/%d is blocked from gaining levels until %s, ignoring",
                level.user_id,
                level.guild_id,
                level.blocked_until,
            )
            return False

        max_last_exp = datetime.now(UTC) - timedelta(minutes=1)
        if level.last_exp > max_last_exp:
            cls.logger.debug(
                "User %d/%d last got XP at %s (max %s), ignoring",
                level.user_id,
                level.guild_id,
                level.last_exp,
                max_last_exp,
            )
            return False
        return True


class LevelCardView(ui.LayoutView):
    def __init__(
        self, user: discord.User | discord.Member, rank: int | None, level: Level
    ):
        super().__init__()

        xp_for_prev = level_to_exp(level.level)
        xp_for_next = level_to_exp(level.level + 1)
        required_xp = xp_for_next - xp_for_prev
        xp_progress = level.exp - xp_for_prev
        xp_percent = (xp_progress / required_xp) * 100

        name = f"## {user.display_name}"
        if rank:
            name += f" | Rank #{rank:,d}"

        self.add_item(
            ui.Container(
                ui.Section(
                    ui.TextDisplay(name),
                    ui.TextDisplay(
                        f"### Level {level.level} | {numerize(xp_progress)}/{numerize(required_xp)}"
                    ),
                    ui.TextDisplay(f"{int(xp_percent)}% to next level"),
                    accessory=ui.Thumbnail(user.display_avatar.with_size(256).url),
                ),
                ui.Separator(),
                ui.TextDisplay(f"{level.exp:,d}/{xp_for_next:,d} XP"),
                accent_colour=level.colour,
            )
        )
