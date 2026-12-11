import asyncio

import discord
import sqlalchemy as sa
from discord import app_commands, ui
from discord.ext import commands
from discord.utils import format_dt

from coffee import CoffeeFox, async_session
from coffee.db import ModLogEntry, Note
from coffee.utils import CoffeeFoxException, PaginateView, text_display


async def setup(bot: CoffeeFox):
    await bot.add_cog(ModLog(bot))


class ModLog(commands.Cog):
    bot: CoffeeFox

    def __init__(self, bot: CoffeeFox):
        super().__init__()
        self.bot = bot

    @commands.hybrid_command("bgc")
    @app_commands.default_permissions(manage_messages=True)
    async def background_check(
        self, ctx: commands.Context, user: discord.User | discord.Member
    ):
        """Do a background check on the given user.

        :param user: The user to check.
        """
        info_command = self.bot.get_command("info user")
        if not info_command:
            raise CoffeeFoxException(
                "`/info user` command not found.", is_user_error=False
            )

        coros = [
            info_command(ctx, user=user),
        ]
        notes_view = await self._notes_inner(ctx, user)
        mod_log_view = await self._mod_logs_inner(ctx, user)
        if notes_view:
            coros.append(ctx.channel.send(view=notes_view))
        if mod_log_view:
            coros.append(ctx.channel.send(view=mod_log_view))
        if not notes_view and not mod_log_view:
            coros.append(
                ctx.channel.send(f"{user.mention} has no notes or mod log entries.")
            )

        await asyncio.gather(*coros)

    @commands.hybrid_group("notes", fallback="show")
    @app_commands.default_permissions(manage_messages=True)
    async def notes(self, ctx: commands.Context, user: discord.User | discord.Member):
        """Show the moderation notes for the given user.

        :param user: The user to look up.
        """
        view = await self._notes_inner(ctx, user)
        await ctx.send(view=view)

    @notes.command("add")
    async def add_note(
        self, ctx: commands.Context, user: discord.User | discord.Member, note: str
    ):
        """Set a note.

        :param user: The user to set a note for.
        :param note: The note, maximum 900 characters.
        """
        assert ctx.guild
        if len(note) > Note.MAX_LENGTH:
            raise CoffeeFoxException(
                f"Note is too long ({len(note)}/{Note.MAX_LENGTH} characters)."
            )

        async with async_session() as session:
            n = Note(
                guild_id=ctx.guild.id,
                user_id=user.id,
                note=note,
                moderator_id=ctx.author.id,
            )
            session.add(n)
            await session.commit()

        await ctx.send(f"**Note #{n.id:,d} taken!\nNote:** {note}")

    @commands.hybrid_command("modlog")
    @app_commands.default_permissions(manage_messages=True)
    async def show_mod_logs(
        self, ctx: commands.Context, user: discord.User | discord.Member
    ):
        """Show the moderation log for the given user.

        :param user: The user to look up.
        """
        view = await self._mod_logs_inner(ctx, user)
        await ctx.send(view=view)

    async def _notes_inner(
        self, ctx: commands.Context, user: discord.User | discord.Member
    ) -> PaginateView[Note]:
        assert ctx.guild
        async with async_session() as session:
            notes = await session.scalars(
                sa.select(Note)
                .where(Note.guild_id == ctx.guild.id, Note.user_id == user.id)
                .order_by(Note.created_at.desc(), Note.id)
            )

        return PaginateView(
            title=f"Notes for {user.name}",
            data=notes.all(),
            transformer=ModLog._render_note,
            user=ctx.author,
            per_page=5,
            fallback_message=f"{user.mention} has no notes.",
        )

    async def _mod_logs_inner(
        self, ctx: commands.Context, user: discord.User | discord.Member
    ) -> PaginateView[ModLogEntry]:
        assert ctx.guild
        async with async_session() as session:
            mod_log_entries = await session.scalars(
                sa.select(ModLogEntry)
                .where(
                    ModLogEntry.guild_id == ctx.guild.id, ModLogEntry.user_id == user.id
                )
                .order_by(ModLogEntry.created_at.desc(), ModLogEntry.id)
            )

        return PaginateView(
            title=f"Mod log for {user.name}",
            data=mod_log_entries.all(),
            transformer=ModLog._render_mod_log,
            user=ctx.author,
            per_page=5,
            fallback_message=f"{user.mention} has no mod log entries.",
        )

    @staticmethod
    def _render_note(_idx: int, note: Note) -> list[ui.Item]:
        return [
            text_display(f"""
            **Note #{note.id:,d}**
            From <@{note.moderator_id}> at {format_dt(note.created_at)}:
            {note.note}
            """)
        ]

    @staticmethod
    def _render_mod_log(_idx: int, entry: ModLogEntry) -> list[ui.Item]:
        time = entry.created_at.strftime("%Y-%m-%d")
        return [
            text_display(f"""
            **#{entry.id:,d} | {entry.type} | {time}**
            Responsible moderator: <@{entry.moderator_id}>
            Reason: {entry.reason}
            """)
        ]
