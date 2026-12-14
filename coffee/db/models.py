from collections.abc import Sequence
from datetime import UTC, datetime
from typing import Any

import sqlalchemy as sa
import sqlalchemy.orm as so
from discord import Status
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.ext.asyncio import AsyncSession

from coffee.db import (
    GuildExport,
    LevelRewardExport,
    ModLogEntryType,
    ModLogExport,
    NonInitException,
    NoteExport,
    UserExport,
    async_session,
)
from coffee.utils import exp_to_level

from .engine import Base


class DatabaseConfig(Base):
    __tablename__ = "bot_config"

    id: so.Mapped[int] = so.mapped_column(sa.Integer(), primary_key=True)

    status: so.Mapped[Status] = so.mapped_column(sa.Enum(Status))
    activity: so.Mapped[str] = so.mapped_column(sa.Text())

    @staticmethod
    async def get() -> "DatabaseConfig":
        async with async_session() as session:
            statement = sa.select(DatabaseConfig).where(DatabaseConfig.id == 1)
            cfg = await session.scalar(statement)
            if cfg:
                return cfg

            cfg = DatabaseConfig(
                status=Status.dnd,
                activity="playing with model trains",
            )
            session.add(cfg)
            await session.commit()
            return cfg

    @staticmethod
    async def update(**kwargs) -> "DatabaseConfig":
        async with async_session() as session:
            statement = (
                sa.update(DatabaseConfig)
                .values(**kwargs)
                .where(DatabaseConfig.id == 1)
                .returning(DatabaseConfig)
            )
            new_cfg = await session.scalar(statement)
            if not new_cfg:
                raise NonInitException("DatabaseConfig", 1)
            await session.commit()
            return new_cfg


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

    reports_channel: so.Mapped[int | None] = so.mapped_column(sa.BigInteger())

    level_rewards: so.Mapped[list["LevelReward"]] = so.relationship()
    levels: so.Mapped[list["Level"]] = so.relationship()

    @staticmethod
    async def get(session: AsyncSession, id: int) -> "Guild":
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
        return GuildExport(
            levels_enabled=self.levels_enabled,
            level_rewards=[
                LevelRewardExport(level=r.level, id=r.role_id)
                for r in self.level_rewards
            ],
            blocked_channels=self.blocked_channels,
            blocked_roles=self.blocked_roles,
        ).model_dump(mode="json")


class LevelReward(Base):
    __tablename__ = "level_rewards"

    guild_id: so.Mapped[int] = so.mapped_column(
        sa.ForeignKey("guilds.id"), primary_key=True, autoincrement=False
    )
    level: so.Mapped[int] = so.mapped_column(sa.Integer(), primary_key=True)
    role_id: so.Mapped[int] = so.mapped_column(sa.BigInteger())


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

    blocked_until: so.Mapped[datetime | None] = so.mapped_column(
        sa.TIMESTAMP(timezone=True)
    )
    blocked_by: so.Mapped[int | None] = so.mapped_column(sa.BigInteger())

    @property
    def level(self) -> int:
        return exp_to_level(self.exp)

    @staticmethod
    async def get_user(
        session: AsyncSession, user_id: int, guild_id: int, commit: bool = True
    ) -> "Level":
        statement = sa.select(Level).where(
            Level.user_id == user_id, Level.guild_id == guild_id
        )
        row = await session.scalar(statement)
        if not row:
            row = Level(
                user_id=user_id,
                guild_id=guild_id,
                last_exp=datetime.fromtimestamp(0, UTC),
            )
            session.add(row)
            if commit:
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
        return UserExport(
            user_id=self.user_id, exp=self.exp, card_color=self.colour
        ).model_dump(mode="json")


class Note(Base):
    MAX_LENGTH = 900

    __tablename__ = "notes"

    id: so.Mapped[int] = so.mapped_column(sa.Integer(), primary_key=True)
    guild_id: so.Mapped[int] = so.mapped_column(sa.ForeignKey("guilds.id"), index=True)
    user_id: so.Mapped[int] = so.mapped_column(sa.BigInteger(), index=True)

    note: so.Mapped[str] = so.mapped_column(sa.Text())
    moderator_id: so.Mapped[int] = so.mapped_column(sa.BigInteger())
    created_at: so.Mapped[datetime] = so.mapped_column(
        sa.TIMESTAMP(timezone=True), default=datetime.now(UTC)
    )

    def to_json(self) -> dict[str, Any]:
        return NoteExport(
            id=self.id,
            user_id=self.user_id,
            moderator_id=self.moderator_id,
            note=self.note,
            created_at=self.created_at,
        ).model_dump(mode="json")


class ModLogEntry(Base):
    __tablename__ = "mod_log"

    id: so.Mapped[int] = so.mapped_column(sa.Integer(), primary_key=True)
    guild_id: so.Mapped[int] = so.mapped_column(sa.ForeignKey("guilds.id"), index=True)
    user_id: so.Mapped[int] = so.mapped_column(sa.BigInteger(), index=True)
    type: so.Mapped[ModLogEntryType] = so.mapped_column(sa.Text())
    moderator_id: so.Mapped[int] = so.mapped_column(sa.BigInteger())
    reason: so.Mapped[str] = so.mapped_column(sa.Text())
    created_at: so.Mapped[datetime] = so.mapped_column(
        sa.TIMESTAMP(timezone=True), default=datetime.now(UTC)
    )

    def to_json(self) -> dict[str, Any]:
        return ModLogExport(
            id=self.id,
            guild_id=self.guild_id,
            action_type=self.type,
            user_id=self.user_id,
            mod_id=self.moderator_id,
            reason=self.reason,
            timestamp=self.created_at,
        ).model_dump(mode="json")
