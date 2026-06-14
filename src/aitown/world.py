"""世界状态：地图、地点、agent、时间。"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

from .models import Agent, Location


class World:
    def __init__(
        self,
        width: int,
        height: int,
        locations: dict[str, Location],
        agents: dict[str, Agent],
        *,
        tick_minutes: int = 30,
        start_hour: int = 8,
    ) -> None:
        self.width = width
        self.height = height
        self.locations = locations
        self.agents = agents
        self.tick_minutes = tick_minutes
        self.start_hour = start_hour
        self.day = 1
        self.tick = 0

    # ---- time helpers ----
    @property
    def minutes(self) -> int:
        return self.start_hour * 60 + self.tick * self.tick_minutes

    @property
    def clock(self) -> str:
        m = self.minutes % (24 * 60)
        return f"{m // 60:02d}:{m % 60:02d}"

    def advance_time(self) -> None:
        self.tick += 1
        if (self.minutes % (24 * 60)) < self.tick_minutes:
            self.day += 1

    # ---- queries ----
    def agents_at(self, location_id: str, exclude: str | None = None) -> list[Agent]:
        return [
            a
            for a in self.agents.values()
            if a.location_id == location_id and a.id != exclude
        ]

    def location_ids(self) -> list[str]:
        return list(self.locations.keys())

    def snapshot(self) -> dict[str, Any]:
        return {
            "day": self.day,
            "tick": self.tick,
            "clock": self.clock,
            "map": {"width": self.width, "height": self.height},
            "locations": [loc.to_dict() for loc in self.locations.values()],
            "agents": [a.to_dict() for a in self.agents.values()],
        }

    # ---- factory ----
    @classmethod
    def from_config(cls, path: str | Path) -> World:
        data = yaml.safe_load(Path(path).read_text())
        m = data["map"]
        locations = {
            loc["id"]: Location(
                id=loc["id"], name=loc["name"], type=loc["type"], x=loc["x"], y=loc["y"]
            )
            for loc in data["locations"]
        }
        agents = {
            a["id"]: Agent(
                id=a["id"],
                name=a["name"],
                persona=a["persona"],
                backstory=a.get("backstory", ""),
                role=a["role"],
                location_id=a["location_id"],
                goal=a.get("goal", ""),
            )
            for a in data["agents"]
        }
        return cls(
            width=m["width"],
            height=m["height"],
            locations=locations,
            agents=agents,
            tick_minutes=data.get("tick_minutes", 30),
            start_hour=data.get("start_hour", 8),
        )
