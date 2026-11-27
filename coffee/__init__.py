from .bot import CoffeeFox
from .db import Base, async_session, engine


class CoffeeFoxException(Exception):
    message: str

    def __init__(self, message: str):
        super().__init__(message)
        self.message = message


__all__ = ["Base", "CoffeeFox", "CoffeeFoxException", "async_session", "engine"]
