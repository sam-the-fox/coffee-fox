import asyncio
import logging
import re

import discord
from discord.ext import commands

from coffee import CoffeeFox, async_session
from coffee.db import Note


async def setup(bot: CoffeeFox):
    await bot.add_cog(CarlInterop(bot))


class CarlInterop(commands.Cog):
    CARL_ID = 235148962103951360
    PLURALKIT_ID = 466378653216014359
    NOTE_STARTS_WITH = "✅ ***Note taken.***\n**Note:** "

    user_id_regex = re.compile(r"<@!?(\d+)>")
    logger = logging.getLogger("cogs.CarlInterop")
    bot: CoffeeFox

    def __init__(self, bot: CoffeeFox):
        self.bot = bot

    @commands.Cog.listener()
    async def on_message(self, message: discord.Message):
        if not message.guild or message.author.id != self.CARL_ID:
            return

        coros = []
        if message.content.startswith(self.NOTE_STARTS_WITH):
            self.logger.info("Message %d seems to be a Carl-bot note", message.id)
            coros.append(self.on_new_note(message))

        if (
            len(message.embeds) > 0
            and message.embeds[0].title
            and " case " in message.embeds[0].title
        ):
            self.logger.info("Message %d seems to be a Carl-bot mod log", message.id)
            coros.append(self.on_new_modlog(message))

        await asyncio.gather(*coros)

    async def on_new_modlog(self, message: discord.Message):
        assert message.guild
        embed = message.embeds[0]

        if (
            not embed.description
            or not embed.footer
            or not embed.footer.text
            or not embed.footer.text.startswith("ID: ")
        ):
            return

    async def on_new_note(self, message: discord.Message):
        assert message.guild
        note = message.content[len(self.NOTE_STARTS_WITH) :]

        orig_message: discord.Message | None = None
        async for potential_match in message.channel.history(limit=10, around=message):
            if (
                (
                    not potential_match.author.bot
                    or potential_match.application_id == self.PLURALKIT_ID
                )
                and "setnote" in potential_match.content.lower()
                and note in potential_match.content
            ):
                orig_message = potential_match
                break

        if not orig_message:
            self.logger.info(
                "Could not find a plausible trigger message for note %d, ignoring",
                message.id,
            )
            return

        matches = list(self.user_id_regex.finditer(orig_message.content))
        user_id = None
        # the first user ID is almost certainly carl-bot, so skip over that one
        for potential_match in matches:
            if int(potential_match.group(1)) != self.CARL_ID:
                user_id = int(potential_match.group(1))
                break

        if not user_id:
            self.logger.info(
                "Could not find a user ID for note %d, ignoring",
                message.id,
            )
            return

        moderator_id = orig_message.author.id
        if orig_message.author.bot:
            moderator_id = await self.bot.pk.get_original_author(orig_message.id)
            if not moderator_id:
                self.logger.info(
                    "Note trigger message %d is proxied by PluralKit but couldn't get original sender ID, ignoring note",
                    orig_message.id,
                )

        async with async_session() as session:
            n = Note(
                guild_id=message.guild.id,
                user_id=user_id,
                moderator_id=moderator_id,
                note=note,
                created_at=message.created_at,
            )
            session.add(n)
            await session.commit()
