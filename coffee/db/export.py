from datetime import datetime
from io import BytesIO
from typing import Annotated, Literal

from discord import File
from pydantic import BaseModel as PydanticBase
from pydantic import (
    ConfigDict,
    Field,
    PlainSerializer,
    RootModel,
    field_validator,
)

Snowflake = Annotated[
    int, PlainSerializer(lambda x: str(x), return_type=str, when_used="json")
]

Colour = Annotated[int, PlainSerializer(lambda x: f"#{x:06x}", return_type=str)]


class BaseModel(PydanticBase):
    model_config = ConfigDict(
        validate_by_alias=True, validate_by_name=True, from_attributes=True
    )


class LevelRewardExport(BaseModel):
    level: int
    id: int = Field(alias="role_id")


class GuildExport(BaseModel):
    levels_enabled: bool
    level_rewards: list[LevelRewardExport]
    blocked_channels: list[Snowflake]
    blocked_roles: list[Snowflake]


class UserExport(BaseModel):
    user_id: Snowflake
    exp: int
    card_color: Colour | None = Field(default=None, alias="colour")

    @field_validator("card_color", mode="before")
    def transform_colour_to_int(cls, value) -> int | None:
        if not value:
            return None
        if isinstance(value, int):
            return value
        if not isinstance(value, str) or not value.startswith("#"):
            return None

        raw_colour = value[1:]
        colour = int(raw_colour, 16)
        if colour < 0 or colour > 16777216:
            return None
        return colour


class LeaderboardExport(RootModel[list[UserExport]]):
    model_config = ConfigDict(
        validate_by_alias=True, validate_by_name=True, from_attributes=True
    )


class NoteExport(BaseModel):
    id: int
    user_id: Snowflake
    moderator_id: Snowflake
    note: str
    timestamp: datetime = Field(alias="created_at")


type ModLogEntryType = Literal["warning", "mute", "unmute", "kick", "ban", "unban"]


class ModLogExport(BaseModel):
    id: int
    action_type: ModLogEntryType = Field(alias="type")
    user_id: Snowflake
    mod_id: Snowflake = Field(alias="moderator_id")
    reason: str | None = Field(default=None)
    timestamp: datetime = Field(alias="created_at")


class ModerationExport(BaseModel):
    guild_id: Snowflake
    mod_logs: list[ModLogExport]
    notes: list[NoteExport]


def export_to_file(filename: str, model: PydanticBase, indent: int = 2) -> File:
    """Exports the given model to a :class:~discord.File."""
    return File(
        filename=filename,
        fp=BytesIO(model.model_dump_json(indent=indent).encode("utf-8")),
    )
