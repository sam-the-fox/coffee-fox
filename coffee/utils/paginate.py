import math
from collections.abc import Callable, Sequence
from typing import override

import discord
from discord import Colour, ui

type Transformer[T] = Callable[[int, T], str] | Callable[[int, T], list[ui.Item]]


class PaginateView[T](ui.LayoutView):
    _user: discord.User | discord.Member

    _per_page: int
    _data: Sequence[T]
    _transformer: Transformer[T]
    _title: str
    _joiner: str
    _fallback_message: str | None

    _current_page: int

    def __init__(
        self,
        *,
        title: str,
        data: Sequence[T],
        transformer: Transformer[T],
        user: discord.User | discord.Member,
        per_page: int = 20,
        joiner: str = "\n",
        timeout: float | None = None,
        fallback_message: str | None = None,
    ):
        super().__init__(timeout=timeout)

        self._user = user
        self._per_page = per_page
        self._data = data
        self._transformer = transformer
        self._title = title
        self._joiner = joiner
        self._fallback_message = fallback_message

        self._current_page = 1
        self._update_container()

    _container = ui.Container()
    action_row = ui.ActionRow()

    @action_row.button(emoji="⏪")
    async def on_first_page(self, interaction: discord.Interaction, _button: ui.Button):
        if self._current_page != 1:
            self._current_page = 1
            self._update_container()

        await self._edit_message(interaction)

    @action_row.button(emoji="⬅️")
    async def on_prev_page(self, interaction: discord.Interaction, _button: ui.Button):
        self._current_page = self._current_page - 1
        self._current_page = max(self._current_page, 1)
        self._update_container()
        await self._edit_message(interaction)

    @action_row.button(emoji="➡️")
    async def on_next_page(self, interaction: discord.Interaction, _button: ui.Button):
        self._current_page = self._current_page + 1
        self._current_page = min(self._current_page, self.total_pages)
        self._update_container()
        await self._edit_message(interaction)

    @action_row.button(emoji="⏩")
    async def on_last_page(self, interaction: discord.Interaction, _button: ui.Button):
        if self._current_page != self.total_pages:
            self._current_page = self.total_pages
            self._update_container()
        await self._edit_message(interaction)

    @override
    async def interaction_check(self, interaction: discord.Interaction):
        return self._user.id == interaction.user.id

    @property
    def total_pages(self) -> int:
        return math.ceil(len(self._data) / self._per_page)

    def _get_page(self, page: int) -> list[ui.Item]:
        if page > self.total_pages or page < 1:
            return self._get_page(1)

        lower = (page - 1) * self._per_page
        upper = min(page * self._per_page, len(self._data))

        data = self._data[lower:upper]
        entries = [self._transformer(i + lower, item) for i, item in enumerate(data)]
        if isinstance(entries[0], str):
            return [ui.TextDisplay(self._joiner.join(entries))]  # ty: ignore[no-matching-overload]
        else:
            return [x for xs in entries for x in xs]  # ty: ignore[invalid-explicit-return]

    async def _edit_message(self, interaction: discord.Interaction) -> None:
        await interaction.response.edit_message(view=self)

    def _update_container(self) -> None:
        self.clear_items()
        if len(self._data) == 0:
            if self._fallback_message:
                self.add_item(ui.TextDisplay(self._fallback_message))
            else:
                self.add_item(ui.TextDisplay("*There are no items.*"))
            return

        self._container = ui.Container(
            ui.TextDisplay(f"## {self._title}"),
            *self._get_page(self._current_page),
            ui.Separator(),
            ui.TextDisplay(f"-# Page {self._current_page}/{self.total_pages}"),
            self.action_row,
            accent_color=Colour.blurple(),
        )
        self.add_item(self._container)
