import logging
from datetime import UTC, datetime

import discord
from discord.ext import commands
from discord.ext.commands import NoPrivateMessage
from discord.utils import format_dt
from humanize import precisedelta

from coffee import CoffeeFox


async def setup(bot: CoffeeFox):
    await bot.add_cog(Info(bot))


class Info(commands.Cog):
    EMBED_FIELD_LENGTH = 950
    logger = logging.getLogger("cogs.Info")

    @commands.hybrid_group("info")
    async def info(self, ctx: commands.Context):
        """Show info for a user, role, or the server."""

    @info.command("server")
    async def guild_info(self, ctx: commands.Context):
        """Show the server's information."""
        if not ctx.guild:
            raise NoPrivateMessage()

        embed = discord.Embed(
            title=f"Info for {ctx.guild.name}",
            colour=discord.Colour.blurple(),
            timestamp=ctx.guild.created_at,
        )
        embed.set_footer(text=f"ID: {ctx.guild.id} | Created:")
        if ctx.guild.icon:
            embed.set_thumbnail(url=ctx.guild.icon.with_size(1024))

        embed.add_field(
            name="Owner",
            value=ctx.guild.owner.name
            if ctx.guild.owner
            else f"<@{ctx.guild.owner_id}>",
        )
        embed.add_field(name="Members", value=f"{ctx.guild.member_count:,d}")
        embed.add_field(
            name="Level",
            value=f"{ctx.guild.premium_tier} ({ctx.guild.premium_subscription_count} boosts)",
        )

        emoji = list(ctx.guild.emojis)
        total_emoji = len(emoji)
        static_emoji = len(list(filter(lambda e: not e.animated, emoji)))
        animated_emoji = len(list(filter(lambda e: e.animated, emoji)))
        embed.add_field(
            name="Emoji",
            value=f"Total: {total_emoji}\nStatic: {static_emoji}\nAnimated: {animated_emoji}",
        )
        embed.add_field(name="Roles", value=str(len(ctx.guild.roles)))

        total_channels = len(ctx.guild.channels) - len(ctx.guild.categories)
        locked_text_channels = len(
            list(filter(Info._is_locked, ctx.guild.text_channels))
        )
        locked_voice_channels = len(
            list(filter(Info._is_locked, ctx.guild.voice_channels))
        )
        embed.add_field(
            name="Channels",
            value=f"""{total_channels} (in {len(ctx.guild.categories)} categories)
            Text: {len(ctx.guild.text_channels)} ({locked_text_channels} locked)
            Voice: {len(ctx.guild.voice_channels)} ({locked_voice_channels} locked)
            """,
        )

        embed.add_field(
            name="Created at",
            value=Info._format_created_at(ctx.guild.created_at, long=False),
            inline=False,
        )

        # features are in SCREAMING_SNAKE_CASE, so convert it to title case first
        features = [
            " ".join([substr.title() for substr in s.lower().split("_")])
            for s in ctx.guild.features
        ]
        embed.add_field(
            name="Features",
            value=", ".join(features) if len(features) > 0 else "None",
            inline=False,
        )

        await ctx.send(embeds=[embed])

    @info.command("role")
    async def role_info(self, ctx: commands.Context, role: discord.Role):
        """Show a role's information.

        :param role: The role to show.
        """
        if not ctx.guild:
            raise NoPrivateMessage()

        embed = discord.Embed(
            title="Role info",
            description=f"`{role.mention}`",
            colour=role.colour if role.colour != 0 else discord.Colour.blurple(),
            timestamp=role.created_at,
        )
        embed.set_footer(text=f"ID: {role.id} | Created:")
        embed.add_field(name="ID", value=str(role.id))
        embed.add_field(name="Name", value=role.name)
        embed.add_field(name="Colour", value=f"#{role.colour.value:06x}")
        embed.add_field(name="Position", value=str(role.position))
        embed.add_field(name="Mentionable", value=str(role.mentionable))
        embed.add_field(name="Shown separately", value=str(role.hoist))

        icon = "None"
        if role.icon:
            icon = f"[Link]({role.icon.url})"
        elif role.unicode_emoji:
            icon = role.unicode_emoji
        embed.add_field(name="Icon", value=icon)
        embed.add_field(name="Bot role", value=str(role.managed))
        embed.add_field(
            name="Created at",
            value=Info._format_created_at(role.created_at, long=False),
            inline=False,
        )

        permissions = []
        for perm in role.permissions.VALID_FLAGS:
            if role.permissions._has_flag(role.permissions.VALID_FLAGS[perm]):
                permissions.append(perm.replace("_", " ").title())
        embed.add_field(
            name="Permissions",
            value=", ".join(sorted(permissions)),
            inline=False,
        )

        await ctx.send(embeds=[embed])

    @staticmethod
    def _is_locked(channel: discord.TextChannel | discord.VoiceChannel) -> bool:
        return channel.permissions_for(channel.guild.default_role).view_channel

    @info.command("user")
    async def user_info(
        self, ctx: commands.Context, user: discord.User | discord.Member | None = None
    ):
        """Show a user's information.

        :param user: The user to show. If not set, show your own information.
        """
        user = user or ctx.author
        if isinstance(user, discord.Member):
            embed = Info._member_info(user)
        else:
            embed = Info._user_info(user)

        await ctx.send(embeds=[embed])

    @staticmethod
    def _member_info(member: discord.Member) -> discord.Embed:
        embed = Info._user_info(member._user)
        embed.colour = member.colour

        embed.add_field(
            name="Nickname",
            value=member.nick or member.global_name or member.name,
        )
        embed.add_field(
            name="Highest role",
            value=member.top_role.name
            if member.top_role != member.guild.default_role
            else "N/A",
        )

        if member.joined_at:
            embed.add_field(
                name="Joined at",
                value=Info._format_created_at(member.joined_at, long=True),
                inline=False,
            )

        roles = ""
        for idx, role in enumerate(reversed(member.roles[1:])):
            if len(roles) > Info.EMBED_FIELD_LENGTH:
                roles += f"and {len(member.roles) - idx} more"
            roles += role.mention
            if idx != len(roles) - 1:
                roles += ", "

        embed.add_field(
            name=f"Roles ({len(member.roles) - 1})",
            value=roles if len(member.roles) != 1 else "No roles",
            inline=False,
        )

        return embed

    @staticmethod
    def _user_info(user: discord.User) -> discord.Embed:
        username = f"{user.name}#{user.discriminator}" if user.bot else user.name
        avatar_url = (user.avatar or user.default_avatar).url
        big_avatar_url = (user.avatar or user.default_avatar).with_size(1024).url

        embed = discord.Embed(
            description=str(user.id),
            timestamp=datetime.now(UTC),
            colour=user.accent_colour or discord.Colour.blurple(),
        )
        embed.set_author(
            name=username,
            icon_url=avatar_url,
        )
        embed.set_thumbnail(url=avatar_url)
        embed.set_footer(text=f"ID: {user.id}")

        embed.add_field(name="User information for", value=user.mention, inline=False)
        embed.add_field(name="Avatar", value=f"[Link]({big_avatar_url})")
        embed.add_field(name="Username", value=username)
        embed.add_field(name="Display name", value=user.global_name or user.name)

        embed.add_field(
            name="Created at",
            value=Info._format_created_at(user.created_at, long=True),
            inline=False,
        )

        return embed

    @staticmethod
    def _format_created_at(created_at: datetime, long: bool = True) -> str:
        now = datetime.now(UTC)
        relative = f"({precisedelta(now - created_at)} ago)"
        if long:
            timestamp_date = discord.utils.format_dt(created_at, "D")
            timestamp_time = discord.utils.format_dt(created_at, "T")
            return f"{timestamp_date} {timestamp_time}\n{relative}"
        return f"{format_dt(created_at)}\n{relative}"
