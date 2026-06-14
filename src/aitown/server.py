"""FastAPI 可视化服务：地图 + agent + 事件时间线，WebSocket 实时推送。

模拟引擎作为后台 asyncio 任务运行，可暂停/继续/调速；网页只是观察窗口，
关掉网页不影响模拟，重开能看到当前世界。
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
from pathlib import Path

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles

from .engine import Engine
from .llm import get_provider
from .memory import MemoryStream
from .store import Store
from .world import World

log = logging.getLogger("aitown.server")

WEB_DIR = Path(__file__).resolve().parents[2] / "web"


class SimState:
    def __init__(self, engine: Engine, tick_interval: float) -> None:
        self.engine = engine
        self.tick_interval = tick_interval
        self.running = True
        self.clients: set[WebSocket] = set()
        self._task: asyncio.Task | None = None

    async def broadcast(self, message: dict) -> None:
        dead = []
        for ws in self.clients:
            try:
                await ws.send_json(message)
            except Exception:
                dead.append(ws)
        for ws in dead:
            self.clients.discard(ws)

    async def loop(self) -> None:
        while True:
            if self.running:
                events = await self.engine.step()
                await self.broadcast(
                    {
                        "type": "tick",
                        "world": self.engine.world.snapshot(),
                        "events": [e.to_dict() for e in events],
                    }
                )
            await asyncio.sleep(self.tick_interval)


def create_app(
    config_path: str = "config/town.yaml",
    db_path: str = "world.db",
    provider_name: str | None = None,
    tick_interval: float = 2.0,
    resume: bool = True,
) -> FastAPI:
    world = World.from_config(config_path)
    store = Store(db_path)
    memstream = MemoryStream()
    if resume:
        if store.load_into(world, memstream):
            log.info("resumed world at day %d tick %d", world.day, world.tick)
    provider = get_provider(provider_name)
    engine = Engine(world, provider, store, memstream)
    sim = SimState(engine, tick_interval)

    @contextlib.asynccontextmanager
    async def lifespan(_app: FastAPI):
        sim._task = asyncio.create_task(sim.loop())
        try:
            yield
        finally:
            if sim._task:
                sim._task.cancel()
                with contextlib.suppress(asyncio.CancelledError):
                    await sim._task
            store.close()

    app = FastAPI(title="AI Town (Mimo)", lifespan=lifespan)

    @app.get("/", response_class=HTMLResponse)
    async def index() -> str:
        return (WEB_DIR / "index.html").read_text()

    @app.get("/state")
    async def state() -> dict:
        return {
            "world": engine.world.snapshot(),
            "events": store.recent_events(80),
            "provider": provider.name,
            "running": sim.running,
        }

    @app.post("/control/{cmd}")
    async def control(cmd: str) -> dict:
        if cmd == "pause":
            sim.running = False
        elif cmd == "resume":
            sim.running = True
        return {"running": sim.running}

    @app.websocket("/ws")
    async def ws(websocket: WebSocket) -> None:
        await websocket.accept()
        sim.clients.add(websocket)
        await websocket.send_json(
            {"type": "init", "world": engine.world.snapshot(), "events": store.recent_events(80)}
        )
        try:
            while True:
                await websocket.receive_text()
        except WebSocketDisconnect:
            sim.clients.discard(websocket)

    if WEB_DIR.exists():
        app.mount("/static", StaticFiles(directory=str(WEB_DIR)), name="static")

    return app
