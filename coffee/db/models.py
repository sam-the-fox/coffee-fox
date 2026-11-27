from collections.abc import Sequence
from datetime import UTC, datetime
from typing import Any

import sqlalchemy as sa
import sqlalchemy.orm as so
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.ext.asyncio import AsyncSession

from coffee.db import NonInitException, async_session
from coffee.utils import exp_to_level

from .engine import Base


class Guild(Base):
    __tablename__ = "guilds"

    id: so.Mapped[int] = so.mapped_column(
        sa.BigInteger(), primary_key=True, autoincrement=False
    )

    levels_enabled: so.Mapped[bool] = so.mapped_column(default=False)
    blocked_roles: so.Mapped[list[int]] = so.mapped_column(
        ARRAY(sa.BigInteger()), default=[]
    )
    blocked_channels: so.Mapped[list[int]] = so.mapped_column(
        ARRAY(sa.BigInteger()), default=[]
    )

    level_rewards: so.Mapped[list["LevelReward"]] = so.relationship()
    levels: so.Mapped[list["Level"]] = so.relationship()

    @staticmethod
    async def get(id: int) -> "Guild":
        async with async_session() as session:
            statement = (
                sa.select(Guild)
                .where(Guild.id == id)
                .options(so.joinedload(Guild.level_rewards))
            )
            guild = await session.scalar(statement)
        if not guild:
            raise NonInitException("Guild", id)
        return guild

    def to_json(self) -> dict[str, Any]:
        return {
            "levels_enabled": self.levels_enabled,
            "level_rewards": [
                {"level": r.level, "id": r.role_id} for r in self.level_rewards
            ],
            "blocked_channels": [str(id) for id in self.blocked_channels],
            "blocked_roles": [str(id) for id in self.blocked_roles],
        }


class LevelReward(Base):
    __tablename__ = "level_rewards"

    guild_id: so.Mapped[int] = so.mapped_column(
        sa.ForeignKey("guilds.id"), primary_key=True, autoincrement=False
    )
    level: so.Mapped[int] = so.mapped_column(sa.Integer(), primary_key=True)
    role_id: so.Mapped[int] = so.mapped_column()


class Level(Base):
    __tablename__ = "levels"

    user_id: so.Mapped[int] = so.mapped_column(
        sa.BigInteger(), primary_key=True, autoincrement=False
    )
    guild_id: so.Mapped[int] = so.mapped_column(
        sa.ForeignKey("guilds.id"), primary_key=True, autoincrement=False
    )

    exp: so.Mapped[int] = so.mapped_column(sa.BigInteger(), default=0)
    last_exp: so.Mapped[datetime] = so.mapped_column(
        sa.TIMESTAMP(timezone=True), default=datetime.now(UTC)
    )
    colour: so.Mapped[int | None] = so.mapped_column(sa.Integer())

    blocked_until: so.Mapped[datetime | None] = so.mapped_column()
    blocked_by: so.Mapped[int | None] = so.mapped_column()

    @property
    def level(self) -> int:
        return exp_to_level(self.exp)

    @staticmethod
    async def get_user(session: AsyncSession, user_id: int, guild_id: int) -> "Level":
        statement = sa.select(Level).where(
            Level.user_id == user_id and Level.guild_id == guild_id
        )
        row = await session.scalar(statement)
        if not row:
            row = Level(
                user_id=user_id,
                guild_id=guild_id,
                last_exp=datetime.fromtimestamp(0, UTC),
            )
            session.add(row)
            await session.commit()
        return row

    @staticmethod
    async def get_leaderboard(guild_id: int) -> Sequence["Level"]:
        async with async_session() as session:
            statement = (
                sa.select(Level)
                .where(Level.guild_id == guild_id)
                .order_by(Level.exp.desc(), Level.user_id)
            )
            levels = await session.scalars(statement)
            return levels.all()

    @staticmethod
    async def get_leaderboard_pos(
        session: AsyncSession, user_id: int, guild_id: int
    ) -> int | None:
        statement = (
            sa.select(Level.user_id)
            .where(Level.guild_id == guild_id)
            .order_by(Level.exp.desc(), Level.user_id)
        )
        for idx, id in enumerate(await session.scalars(statement)):
            if user_id == id:
                return idx + 1
        return None

    def to_json(self) -> dict[str, Any]:
        out = {
            "user_id": str(self.user_id),
            "exp": self.exp,
        }
        if self.colour:
            out["card_color"] = f"#{self.colour:06x}"
        return out

    @staticmethod
    def from_json(guild_id: int, input: dict[str, Any]) -> "Level | None":
        if "user_id" not in input or "exp" not in input:
            return None
        if not isinstance(input["exp"], int):
            return None

        level = Level(
            guild_id=guild_id, user_id=int(input["user_id"]), exp=input["exp"]
        )
        if (
            "card_color" in input
            and isinstance(input["card_color"], str)
            and input["card_color"].startswith("#")
        ):
            raw_colour = input["card_color"][1:]
            colour = int(raw_colour, 16)
            if colour > 0 and colour <= 16777216:
                level.colour = colour

        return level
