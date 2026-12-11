from typing import override

import discord
from discord import ui
from discord.ext import commands


async def yes_no(
    ctx: commands.Context,
    message: str,
    *,
    timeout: float = 180.0,
    yes: str = "Yes",
    no: str = "No",
    yes_is_dangerous: bool = False,
) -> bool:
    """Asks the user a yes/no question.

    :param ctx: The context of the command invoking this function.
    :param message: The question to ask the user.
    :param timeout: After how long the question will time out in seconds, if no answer is given. Defaults to 180 seconds.
    :param yes: The text used for the "Yes" button.
    :param no: The text used for the "No" button.
    :param yes_is_dangerous: Whether "Yes" leads to a dangerous action. If set, the "Yes" button will be red.

    :returns: The answer the user gave, or `False` if the question timed out.
    """

    view = _YesNoView(ctx.author, message, timeout, yes, no, yes_is_dangerous)
    await ctx.send(view=view)
    await view.wait()
    return view.said_yes


class _YesNoView(ui.LayoutView):
    _user: discord.User | discord.Member
    _yes: bool

    _message: ui.TextDisplay
    _yes_button: ui.Button
    _no_button: ui.Button

    def __init__(
        self,
        user: discord.User | discord.Member,
        message: str,
        timeout: float,
        yes: str,
        no: str,
        yes_is_dangerous: bool,
    ):
        super().__init__(timeout=timeout)

        self._user = user
        self._yes = False

        yes_style = (
            discord.ButtonStyle.danger
            if yes_is_dangerous
            else discord.ButtonStyle.success
        )
        no_style = (
            discord.ButtonStyle.success
            if yes_is_dangerous
            else discord.ButtonStyle.danger
        )

        self._message = ui.TextDisplay(message)
        self._yes_button = ui.Button(label=yes, style=yes_style)
        self._yes_button.callback = self.handle_yes
        self._no_button = ui.Button(label=no, style=no_style)
        self._no_button.callback = self.handle_no
        self.update(disabled=False)

    def update(self, disabled: bool):
        self._yes_button.disabled = disabled
        self._no_button.disabled = disabled

        self.clear_items().add_item(self._message).add_item(
            ui.ActionRow(self._yes_button, self._no_button)
        )

    @override
    async def interaction_check(self, interaction: discord.Interaction):
        if interaction.user.id == self._user.id:
            return True

        await interaction.response.edit_message(view=self)

    async def handle_yes(self, interaction: discord.Interaction):
        self._yes = True
        self.stop()
        self.update(disabled=True)
        await interaction.response.edit_message(view=self)

    async def handle_no(self, interaction: discord.Interaction):
        self._yes = False
        self.stop()
        self.update(disabled=True)
        await interaction.response.edit_message(view=self)

    @property
    def said_yes(self) -> bool:
        return self._yes
