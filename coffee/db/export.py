from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, PlainSerializer, field_validator

Snowflake = Annotated[
    int, PlainSerializer(lambda x: str(x), return_type=str, when_used="json")
]

Colour = Annotated[int, PlainSerializer(lambda x: f"#{x:06x}", return_type=str)]

# Colour = Annotated[int, PlainSerializer(lambda x: x, return_type=int)]


class LevelRewardExport(BaseModel):
    level: int
    id: int


class GuildExport(BaseModel):
    model_config = ConfigDict(coerce_numbers_to_str=True)

    levels_enabled: bool
    level_rewards: list[LevelRewardExport]
    blocked_channels: list[Snowflake]
    blocked_roles: list[Snowflake]


class UserExport(BaseModel):
    model_config = ConfigDict(coerce_numbers_to_str=True)

    user_id: Snowflake
    exp: int
    card_color: Colour | None = Field(default=None)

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


class LeaderboardExport(BaseModel):
    users: list[UserExport]


class NoteExport(BaseModel):
    id: int
    user_id: Snowflake
    moderator_id: Snowflake
    note: str
    created_at: datetime


type ModLogEntryType = Literal["warning", "mute", "unmute", "kick", "ban", "unban"]


class ModLogExport(BaseModel):
    id: int
    guild_id: Snowflake
    action_type: ModLogEntryType
    user_id: Snowflake
    mod_id: Snowflake
    reason: str
    timestamp: datetime
