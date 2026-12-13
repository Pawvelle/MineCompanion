"""Data shared by model providers, game clients and skills."""

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

ActionStatus = Literal["accepted", "running", "succeeded", "failed", "cancelled", "timed_out"]
ACTIVE = {"accepted", "running"}


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class Decision(StrictModel):
    reply: str = Field(max_length=300)
    tool: str | None
    arguments: dict[str, Any]
    continue_task: bool = False


class Action(StrictModel):
    id: str
    name: str
    status: ActionStatus
    reason: str | None = None
    data: dict[str, Any] = Field(default_factory=dict)


class Event(StrictModel):
    seq: int
    session: str
    type: Literal["chat", "action", "connection"]
    data: dict[str, Any]


class Resource(StrictModel):
    name: str
    position: dict[str, float]


class NearbyEntity(Resource):
    distance: float
    threat: bool
    edible_source: bool = False


class State(StrictModel):
    connected: bool
    username: str
    position: dict[str, float] | None = None
    health: float | None = None
    food: float | None = None
    inventory: list[dict[str, Any]] = Field(default_factory=list)
    inventory_slots: list[dict[str, Any]] = Field(default_factory=list)
    players: list[str] = Field(default_factory=list)
    player_positions: dict[str, dict[str, float]] = Field(default_factory=dict)
    action: Action | None = None
    version: str | None = None
    entities: list[NearbyEntity] = Field(default_factory=list)
    game_session: str | None = None
    dimension: str | None = None
    equipment: dict[str, dict[str, Any]] = Field(default_factory=dict)
    resources: list[Resource] = Field(default_factory=list)


class SkillResult(StrictModel):
    status: ActionStatus
    message: str = ""
    data: dict[str, Any] = Field(default_factory=dict)
