from sqlalchemy.ext.asyncio import AsyncAttrs, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase

from config import Config


class Base(AsyncAttrs, DeclarativeBase): ...


engine = create_async_engine(Config.database.url, echo=Config.database.echo)
async_session = async_sessionmaker(engine, expire_on_commit=False)
