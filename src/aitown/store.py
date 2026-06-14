"""SQLite 持久化：世界状态、记忆、关系、事件。支持崩溃/重启续跑。"""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from .memory import MemoryStream
from .models import Event, Memory, Relationship
from .world import World

_SCHEMA = """
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS agents (
    id TEXT PRIMARY KEY, location_id TEXT, goal TEXT, mood TEXT, energy REAL
);
CREATE TABLE IF NOT EXISTS relationships (
    agent_id TEXT, other_id TEXT, sentiment REAL, familiarity REAL, tag TEXT,
    PRIMARY KEY (agent_id, other_id)
);
CREATE TABLE IF NOT EXISTS memories (
    id INTEGER PRIMARY KEY AUTOINCREMENT, agent_id TEXT, kind TEXT, text TEXT,
    created_tick INTEGER, importance REAL, last_access_tick INTEGER
);
CREATE TABLE IF NOT EXISTS events (
    id INTEGER PRIMARY KEY AUTOINCREMENT, tick INTEGER, type TEXT,
    actor_id TEXT, target_id TEXT, location_id TEXT, text TEXT
);
"""


class Store:
    def __init__(self, path: str | Path) -> None:
        self.path = str(path)
        parent = Path(self.path).parent
        if str(parent) not in ("", "."):
            parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(self.path)
        self.conn.executescript(_SCHEMA)
        self.conn.commit()

    def close(self) -> None:
        self.conn.close()

    # ---- write ----
    def save_world_meta(self, world: World) -> None:
        self.conn.executemany(
            "INSERT OR REPLACE INTO meta(key,value) VALUES(?,?)",
            [("day", str(world.day)), ("tick", str(world.tick))],
        )

    def save_agents(self, world: World) -> None:
        for a in world.agents.values():
            self.conn.execute(
                "INSERT OR REPLACE INTO agents(id,location_id,goal,mood,energy) VALUES(?,?,?,?,?)",
                (a.id, a.location_id, a.goal, a.mood, a.energy),
            )
            for rel in a.relationships.values():
                self.conn.execute(
                    "INSERT OR REPLACE INTO relationships"
                    "(agent_id,other_id,sentiment,familiarity,tag) VALUES(?,?,?,?,?)",
                    (a.id, rel.other_id, rel.sentiment, rel.familiarity, rel.tag),
                )

    def add_event(self, ev: Event) -> int:
        cur = self.conn.execute(
            "INSERT INTO events(tick,type,actor_id,target_id,location_id,text) VALUES(?,?,?,?,?,?)",
            (ev.tick, ev.type, ev.actor_id, ev.target_id, ev.location_id, ev.text),
        )
        return int(cur.lastrowid)

    def add_memory(self, mem: Memory) -> int:
        cur = self.conn.execute(
            "INSERT INTO memories(agent_id,kind,text,created_tick,importance,last_access_tick)"
            " VALUES(?,?,?,?,?,?)",
            (mem.agent_id, mem.kind, mem.text, mem.created_tick, mem.importance, mem.last_access_tick),
        )
        return int(cur.lastrowid)

    def commit(self) -> None:
        self.conn.commit()

    # ---- read ----
    def recent_events(self, limit: int = 100) -> list[dict]:
        rows = self.conn.execute(
            "SELECT id,tick,type,actor_id,target_id,location_id,text FROM events"
            " ORDER BY id DESC LIMIT ?",
            (limit,),
        ).fetchall()
        keys = ["id", "tick", "type", "actor_id", "target_id", "location_id", "text"]
        return [dict(zip(keys, r, strict=True)) for r in reversed(rows)]

    def load_into(self, world: World, memstream: MemoryStream) -> bool:
        """从已有 db 恢复世界。返回是否恢复成功（之前有进度）。"""
        meta = dict(self.conn.execute("SELECT key,value FROM meta").fetchall())
        if "tick" not in meta:
            return False
        world.day = int(meta.get("day", 1))
        world.tick = int(meta.get("tick", 0))
        for aid, loc, goal, mood, energy in self.conn.execute(
            "SELECT id,location_id,goal,mood,energy FROM agents"
        ):
            if aid in world.agents:
                ag = world.agents[aid]
                ag.location_id, ag.goal, ag.mood, ag.energy = loc, goal, mood, energy
        for aid, oid, sent, fam, tag in self.conn.execute(
            "SELECT agent_id,other_id,sentiment,familiarity,tag FROM relationships"
        ):
            if aid in world.agents:
                world.agents[aid].relationships[oid] = Relationship(oid, sent, fam, tag)
        for aid, kind, text, ct, imp, la in self.conn.execute(
            "SELECT agent_id,kind,text,created_tick,importance,last_access_tick FROM memories"
        ):
            memstream.add(Memory(aid, kind, text, ct, imp, la))
        return True

    def export_json(self) -> str:
        return json.dumps(
            {
                "events": self.recent_events(10000),
            },
            ensure_ascii=False,
            indent=2,
        )
