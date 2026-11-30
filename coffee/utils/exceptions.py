from discord.ext import commands
from pydantic import ValidationError


class CoffeeFoxException(commands.CommandError):
    message: str
    is_user_error: bool

    def __init__(self, message: str, is_user_error: bool = True):
        super().__init__(message)
        self.message = message
        self.is_user_error = is_user_error

    @classmethod
    def from_pydantic_error(
        cls, message: str, exc: ValidationError, is_user_error: bool = True
    ):
        return cls(
            f"{message}\n```\n{exc.json(include_url=False, indent=2)}\n```",
            is_user_error=is_user_error,
        )
