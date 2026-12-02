import io
import json
import logging
from datetime import UTC, datetime, timedelta

import discord
import pydantic
import sqlalchemy as sa
import sqlalchemy.orm as so
from discord import Colour, app_commands, ui
from discord.ext import commands
from discord.ext.commands import NoPrivateMessage
from sqlalchemy.dialects.postgresql import insert as upsert

from coffee import CoffeeFox, async_session
from coffee.db import (
    Guild,
    GuildExport,
    LeaderboardExport,
    Level,
    LevelReward,
    NonInitException,
)
from coffee.utils import CoffeeFoxException, Duration, PaginateView, indefinite_time


async def setup(bot: CoffeeFox):
    await bot.add_cog(LevelConfig(bot))


def channel_name(channel: discord.abc.GuildChannel) -> str:
    return (
        channel.name
        if isinstance(channel, discord.CategoryChannel)
        else channel.mention
    )


class LevelConfig(commands.Cog):
    logger = logging.getLogger("cogs.LevelConfig")

    @commands.hybrid_group("nolevels", fallback="add")
    @app_commands.default_permissions(manage_messages=True)
    async def nolevels(
        self,
        ctx: commands.Context,
        user: discord.User | discord.Member,
        duration: Duration | None = None,
    ):
        """Block a user from gaining levels for the specified duration.

        Args:
            ctx: The command context.
            user: The user to block from gaining levels.
            duration: The duration to block them for."""
        if not ctx.guild:
            raise NoPrivateMessage()

        # Can't have indefinite level blocks... so a None duration is 500 years
        if not duration:
            duration = timedelta(days=500 * 365)  # ty: ignore[invalid-assignment]

        async with async_session.begin() as session:
            level = await Level.get_user(session, user.id, ctx.guild.id, commit=False)
            level.blocked_until = datetime.now(UTC) + duration  # ty: ignore[unsupported-operator]
            level.blocked_by = ctx.author.id
            await session.commit()

        await ctx.reply(
            f"Success! {user.mention} can no longer"
            + f"gain levels {indefinite_time(level.blocked_until)}!"  # ty: ignore[invalid-argument-type]
        )

    @nolevels.command("list")
    async def nolevels_list(self, ctx: commands.Context):
        """Show the list of users currently blocked from gaining levels."""
        if not ctx.guild:
            raise NoPrivateMessage()

        async with async_session() as session:
            statement = (
                sa.select(Level)
                .where(Level.guild_id == ctx.guild.id, Level.blocked_until != None)
                .order_by(Level.blocked_until)
                .order_by(Level.user_id)
            )
            blocked_users = (await session.scalars(statement)).all()

        view = PaginateView[Level](
            title=f"Noleveled users for {ctx.guild.name}",
            data=blocked_users,
            transformer=lambda _, l: (
                f"<@{l.user_id}> ({l.user_id})\n"
                + indefinite_time(l.blocked_until)  # ty: ignore[invalid-argument-type]
                + f"\nby <@{l.blocked_by}> ({l.blocked_by})"
            ),
            user=ctx.author,
            joiner="\n\n",
        )
        await ctx.send(view=view)

    @nolevels.command("remove")
    async def nolevels_remove(
        self, ctx: commands.Context, user: discord.User | discord.Member
    ):
        """Let a user gain levels again.

        Args:
            ctx: The command context.
            user: The user to remove from the nolevels list."""
        if not ctx.guild:
            raise NoPrivateMessage()

        async with async_session.begin() as session:
            level = await Level.get_user(session, user.id, ctx.guild.id, commit=False)
            level.blocked_until = None
            level.blocked_by = None
            await session.commit()

        await ctx.reply(f"Success! {user.mention} can gain levels again!")

    @commands.hybrid_group("level-cfg", fallback="show")
    @commands.guild_only()
    @app_commands.default_permissions(manage_guild=True)
    async def level_config(self, ctx: commands.Context):
        """Show this server's level configuration."""

        if not ctx.guild:
            raise NoPrivateMessage()
        async with async_session() as session:
            config = await Guild.get(session, ctx.guild.id)
        await ctx.send(view=GuildConfigView(ctx.guild, config))

    @level_config.group("rewards", fallback="show")
    async def rewards(self, ctx: commands.Context):
        """Show this server's current level rewards."""
        return await self.level_config(ctx)

    @rewards.command("add")
    async def add_reward(self, ctx: commands.Context, level: int, role: discord.Role):
        """Add a level reward.

        Args:
            ctx: The command context.
            level: The level the reward should be given at.
            role: The role to give as a reward.
        """
        if not ctx.guild:
            raise NoPrivateMessage()

        async with async_session.begin() as session:
            reward = await session.scalar(
                sa.select(LevelReward).where(
                    LevelReward.guild_id == ctx.guild.id, LevelReward.level == level
                )
            )
            print(
                sa.select(LevelReward).where(
                    LevelReward.guild_id == ctx.guild.id, LevelReward.level == level
                )
            )
            if reward:
                return await ctx.send(
                    "There is already a reward at that level. "
                    + "Remove it with `/level-cfg rewards remove` before adding a new reward."
                )

            await session.execute(
                sa.insert(LevelReward).values(
                    guild_id=ctx.guild.id, level=level, role_id=role.id
                )
            )
            await session.commit()

        await ctx.send(
            f"Success! {role.mention} will now be given to users who reach level {level}."
        )

    @rewards.command("remove")
    async def remove_reward(self, ctx: commands.Context, level: int):
        """Remove a level reward.

        Args:
            ctx: The command context.
            level: The level to remove the reward from.
        """
        if not ctx.guild:
            raise NoPrivateMessage()

        async with async_session.begin() as session:
            reward = await session.scalar(
                sa.select(LevelReward).where(
                    LevelReward.guild_id == ctx.guild.id, LevelReward.level == level
                )
            )
            if not reward:
                return await ctx.send("There is already no reward at that level.")

            await session.execute(
                sa.delete(LevelReward).where(
                    LevelReward.guild_id == ctx.guild.id, LevelReward.level == level
                )
            )
            await session.commit()

        await ctx.send(
            f"Removed the reward at level {level}! "
            + f"Users will no longer be given <@&{reward.role_id}> when they reach it."
        )

    @level_config.group("blocked-channels", fallback="show")
    async def blocked_channels(self, ctx: commands.Context):
        """Show this server's current blocked channels."""
        return await self.level_config(ctx)

    @blocked_channels.command("add")
    async def add_channel(
        self,
        ctx: commands.Context,
        channel: discord.CategoryChannel
        | discord.TextChannel
        | discord.ForumChannel
        | discord.VoiceChannel,
    ):
        """Add a channel to the blocked channels list.

        Args:
            ctx: The command context.
            channel: The channel to add."""
        if not ctx.guild:
            raise NoPrivateMessage()

        async with async_session.begin() as session:
            config = await Guild.get(session, ctx.guild.id)
            if channel.id in config.blocked_channels:
                return await ctx.send(
                    f"{channel_name(channel)} is already on the channel blocklist."
                )
            config.blocked_channels = config.blocked_channels + [channel.id]
            await session.commit()
        await ctx.send(f"Added {channel_name(channel)} to the blocklist!")

    @blocked_channels.command(name="remove")
    async def remove_channel(
        self,
        ctx: commands.Context,
        channel: discord.CategoryChannel
        | discord.TextChannel
        | discord.ForumChannel
        | discord.VoiceChannel,
    ):
        """Remove a channel from the blocked channels list.

        Args:
            ctx: The command context.
            channel: The channel to remove."""
        if not ctx.guild:
            raise NoPrivateMessage()

        async with async_session.begin() as session:
            config = await Guild.get(session, ctx.guild.id)
            if channel.id not in config.blocked_channels:
                return await ctx.send(
                    f"{channel_name(channel)} is already not on the channel blocklist."
                )
            config.blocked_channels = [
                c for c in config.blocked_channels if c != channel.id
            ]
            await session.commit()
        await ctx.send(content=f"Removed {channel_name(channel)} from the blocklist!")

    @level_config.group("blocked-roles", fallback="show")
    async def blocked_roles(self, ctx: commands.Context):
        """Show this server's current blocked roles."""
        return await self.level_config(ctx)

    @blocked_roles.command("add")
    async def add_role(
        self,
        ctx: commands.Context,
        role: discord.Role,
    ):
        """Add a role to the blocked roles list, preventing users with the role from gaining levels.

        Args:
            ctx: The command context.
            role: The role to add."""
        if not ctx.guild:
            raise NoPrivateMessage()

        async with async_session.begin() as session:
            config = await Guild.get(session, ctx.guild.id)
            if role.id in config.blocked_roles:
                return await ctx.send(
                    f"{role.mention} is already on the role blocklist."
                )
            config.blocked_roles = config.blocked_roles + [role.id]
            await session.commit()
        await ctx.send(f"Added {role.mention} to the blocklist!")

    @blocked_roles.command(name="remove")
    async def remove_role(self, ctx: commands.Context, role: discord.Role):
        """Remove a role from the blocked roles list, allowing users with the role to gain levels again.

        Args:
            ctx: The command context.
            role: The role to remove."""
        if not ctx.guild:
            raise NoPrivateMessage()

        async with async_session.begin() as session:
            config = await Guild.get(session, ctx.guild.id)
            if role.id not in config.blocked_roles:
                return await ctx.send(
                    f"{role.mention} is already not on the role blocklist."
                )
            config.blocked_roles = [r for r in config.blocked_roles if r != role.id]
            await session.commit()
        await ctx.send(content=f"Removed {role.mention} from the blocklist!")

    @level_config.command("export")
    async def export(self, ctx: commands.Context):
        """Export this server's level configuration and user levels."""
        await ctx.defer()

        if not ctx.guild:
            raise NoPrivateMessage()

        async with async_session() as session:
            config = await Guild.get(session, ctx.guild.id)
        config_export = io.BytesIO(
            json.dumps(config.to_json(), indent="  ").encode("utf-8")
        )
        levels = await Level.get_leaderboard(ctx.guild.id)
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
            export = LeaderboardExport(users=file)
        except pydantic.ValidationError as exc:
            raise CoffeeFoxException.from_pydantic_error("Invalid export file.", exc)

        async with async_session.begin() as session:
            for l in export.users:
                statement = upsert(Level).values(
                    {
                        "user_id": l.user_id,
                        "guild_id": ctx.guild.id,
                        "exp": l.exp,
                        "colour": l.card_color,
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


class GuildConfigView(ui.LayoutView):
    def __init__(self, guild: discord.Guild, config: Guild):
        super().__init__()

        container = ui.Container(
            ui.TextDisplay(f"**Levels enabled?** {config.levels_enabled}"),
            accent_color=Colour.blurple(),
        )

        if len(config.level_rewards) > 0:
            all_rewards = config.level_rewards
            all_rewards.sort(key=lambda r: r.level)
            rewards = "\n".join(
                [
                    f"Level {reward.level}: <@&{reward.role_id}>"
                    for reward in all_rewards
                ]
            )
            container.add_item(ui.Separator()).add_item(
                ui.TextDisplay(f"## Level rewards\n{rewards}")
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
