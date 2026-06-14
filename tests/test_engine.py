"""用 MockProvider 跑确定性的引擎测试（不消耗 token）。"""

from __future__ import annotations

import asyncio
import tempfile
from pathlib import Path

from aitown.engine import Engine
from aitown.llm import extract_json
from aitown.llm.mock import MockProvider
from aitown.memory import MemoryStream
from aitown.store import Store
from aitown.world import World

CONFIG = str(Path(__file__).resolve().parents[1] / "config" / "town.yaml")


def _engine(tmp: str) -> Engine:
    world = World.from_config(CONFIG)
    store = Store(Path(tmp) / "t.db")
    return Engine(world, MockProvider(seed=1), store, MemoryStream())


def test_extract_json_variants():
    assert extract_json('{"a":1}') == {"a": 1}
    assert extract_json('```json\n{"a":2}\n```') == {"a": 2}
    assert extract_json('sure: {"a":3} done') == {"a": 3}


def test_world_loads_ten_agents():
    w = World.from_config(CONFIG)
    assert len(w.agents) == 10
    assert len(w.locations) >= 5


def test_tick_runs_and_persists():
    with tempfile.TemporaryDirectory() as tmp:
        eng = _engine(tmp)
        events = asyncio.run(eng.step())
        assert eng.world.tick == 1
        assert isinstance(events, list)
        # 至少应产生一些事件并写入 db
        assert len(eng.store.recent_events(100)) >= 1


def test_clock_advances():
    w = World.from_config(CONFIG)
    start = w.clock
    w.advance_time()
    assert w.clock != start


def test_resume_from_db():
    with tempfile.TemporaryDirectory() as tmp:
        db = str(Path(tmp) / "r.db")
        w1 = World.from_config(CONFIG)
        s1 = Store(db)
        eng = Engine(w1, MockProvider(seed=2), s1, MemoryStream())
        asyncio.run(eng.step())
        asyncio.run(eng.step())
        tick_before = w1.tick
        s1.close()

        w2 = World.from_config(CONFIG)
        s2 = Store(db)
        ms2 = MemoryStream()
        assert s2.load_into(w2, ms2) is True
        assert w2.tick == tick_before
        s2.close()


def test_relationships_form_over_time():
    with tempfile.TemporaryDirectory() as tmp:
        eng = _engine(tmp)
        for _ in range(15):
            asyncio.run(eng.step())
        # 经过多次互动后，应至少有人建立了非陌生人关系
        any_known = any(
            r.tag != "stranger"
            for a in eng.world.agents.values()
            for r in a.relationships.values()
        )
        assert any_known
