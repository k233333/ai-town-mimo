"""命令行入口。

  aitown run   --provider mock --ticks 30        # headless 跑 N tick
  aitown serve --provider mimo --interval 2      # 启 Web 可视化 + 后台模拟
"""

from __future__ import annotations

import argparse
import asyncio
import logging

from .engine import Engine
from .llm import get_provider
from .memory import MemoryStream
from .store import Store
from .world import World


def _run(args: argparse.Namespace) -> None:
    world = World.from_config(args.config)
    store = Store(args.db)
    memstream = MemoryStream()
    if args.resume and store.load_into(world, memstream):
        print(f"[resume] day {world.day} tick {world.tick}")
    engine = Engine(world, get_provider(args.provider), store, memstream)

    async def go() -> None:
        for _ in range(args.ticks):
            events = await engine.step()
            print(f"--- Day {world.day} {world.clock} (tick {world.tick}) ---")
            for e in events:
                print(f"  [{e.type}] {e.text}")
        store.close()

    asyncio.run(go())


def _serve(args: argparse.Namespace) -> None:
    import uvicorn

    from .server import create_app

    app = create_app(
        config_path=args.config,
        db_path=args.db,
        provider_name=args.provider,
        tick_interval=args.interval,
        resume=args.resume,
    )
    uvicorn.run(app, host=args.host, port=args.port, log_level="info")


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    p = argparse.ArgumentParser(prog="aitown", description="AI 小镇模拟（Mimo 驱动）")
    p.add_argument("--config", default="config/town.yaml")
    p.add_argument("--db", default="world.db")
    p.add_argument("--provider", default=None, help="mimo|mock|openai (默认 mimo / 看环境变量)")
    p.add_argument("--no-resume", dest="resume", action="store_false", help="不从已有 db 续跑")

    sub = p.add_subparsers(dest="cmd", required=True)

    pr = sub.add_parser("run", help="headless 运行 N 个 tick")
    pr.add_argument("--ticks", type=int, default=20)
    pr.set_defaults(func=_run)

    ps = sub.add_parser("serve", help="启动 Web 可视化 + 后台模拟")
    ps.add_argument("--host", default="127.0.0.1")
    ps.add_argument("--port", type=int, default=8000)
    ps.add_argument("--interval", type=float, default=2.0, help="每个 tick 的真实秒数")
    ps.set_defaults(func=_serve)

    args = p.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
