from textwrap import dedent as inner_dedent

from discord.ui import TextDisplay


def dedent(s: str) -> str:
    """Dedents a template string while also stripping leading/trailing whitespace."""
    return inner_dedent(s).strip()


def text_display(s: str) -> TextDisplay:
    """Creates a :class:`~discord.ui.TextDisplay` with the given string,
    dedented as in :func:`dedent`.
    """
    return TextDisplay(dedent(s))


__all__ = ["dedent", "text_display"]
