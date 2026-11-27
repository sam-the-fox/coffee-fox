import math
from collections.abc import Callable, Sequence
from typing import override

import discord
from discord import Colour, ui


def _build_container(
    title: str,
    content: str,
    current_page: int,
    total_pages: int,
) -> ui.Container:
    return ui.Container(
        ui.TextDisplay(f"## {title}"),
        ui.TextDisplay(content),
        ui.Separator(),
        ui.TextDisplay(f"-# Page {current_page}/{total_pages}"),
        accent_color=Colour.blurple(),
    )


class PaginateView[T](ui.LayoutView):
    _user: discord.User | discord.Member

    _per_page: int
    _data: Sequence[T]
    _transformer: Callable[[int, T], str]
    _title: str
    _joiner: str

    _content: str
    _current_page: int

    def __init__(
        self,
        title: str,
        data: Sequence[T],
        transformer: Callable[[int, T], str],
        user: discord.User | discord.Member,
        per_page: int = 20,
        joiner: str = "\n",
        timeout: float | None = None,
    ):
        super().__init__(timeout=timeout)

        self._user = user
        self._per_page = per_page
        self._data = data
        self._transformer = transformer
        self._title = title
        self._joiner = joiner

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

    def _get_page(self, page: int) -> str:
        if page > self.total_pages or page < 1:
            return self._get_page(1)

        lower = (page - 1) * self._per_page
        upper = min(page * self._per_page, len(self._data))

        data = self._data[lower:upper]
        return self._joiner.join(
            [self._transformer(i + lower, item) for i, item in enumerate(data)]
        )

    async def _edit_message(self, interaction: discord.Interaction) -> None:
        await interaction.response.edit_message(view=self)

    def _update_container(self) -> None:
        self.remove_item(self._container)
        self.remove_item(self.action_row)
        self._container = _build_container(
            self._title,
            self._get_page(self._current_page),
            self._current_page,
            self.total_pages,
        )
        self.add_item(self._container)
        self.add_item(self.action_row)
