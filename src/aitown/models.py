"""核心数据模型。"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class Location:
    id: str
    name: str
    type: str  # house | workplace | cafe | plaza | park ...
    x: int
    y: int

    def to_dict(self) -> dict[str, Any]:
        return {"id": self.id, "name": self.name, "type": self.type, "x": self.x, "y": self.y}


@dataclass
class Memory:
    agent_id: str
    kind: str  # observation | dialogue | reflection | plan
    text: str
    created_tick: int
    importance: float = 1.0
    last_access_tick: int = 0
    id: int | None = None


@dataclass
class Relationship:
    other_id: str
    sentiment: float = 0.0  # -1..1
    familiarity: float = 0.0  # 0..1
    tag: str = "stranger"  # stranger | acquaintance | friend | rival

    def to_dict(self) -> dict[str, Any]:
        return {
            "other_id": self.other_id,
            "sentiment": round(self.sentiment, 3),
            "familiarity": round(self.familiarity, 3),
            "tag": self.tag,
        }


@dataclass
class Agent:
    id: str
    name: str
    persona: str
    backstory: str
    role: str
    location_id: str
    goal: str = ""
    energy: float = 1.0
    mood: str = "neutral"
    relationships: dict[str, Relationship] = field(default_factory=dict)

    def rel(self, other_id: str) -> Relationship:
        if other_id not in self.relationships:
            self.relationships[other_id] = Relationship(other_id=other_id)
        return self.relationships[other_id]

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "persona": self.persona,
            "role": self.role,
            "location_id": self.location_id,
            "goal": self.goal,
            "mood": self.mood,
            "energy": round(self.energy, 2),
            "relationships": {k: v.to_dict() for k, v in self.relationships.items()},
        }


@dataclass
class Event:
    tick: int
    type: str  # move | talk | wait | reflect | system
    actor_id: str
    location_id: str
    target_id: str | None = None
    text: str = ""
    id: int | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "tick": self.tick,
            "type": self.type,
            "actor_id": self.actor_id,
            "target_id": self.target_id,
            "location_id": self.location_id,
            "text": self.text,
        }
