"""应用装配：create_app 工厂（测试可注入 tmp 库、关调度）。"""
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from starlette.middleware.sessions import SessionMiddleware

from app import auth
from app.api import crawl as crawl_api
from app.api import scores as scores_api
from app.api import studio as studio_api
from app.api import topics as topics_api
from app.config import get_secret, load_config
from app.db import DEFAULT_DB_PATH, connect, init_db
from app.scheduler import should_backfill_today, start_scheduler
from app.services import scorer
from app.services.crawler import run_crawl


def create_app(db_path: Path | None = None, start_sched: bool = True) -> FastAPI:
    cfg = load_config()
    db_path = Path(db_path) if db_path else DEFAULT_DB_PATH
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = connect(db_path)
    init_db(conn)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        sched = None
        if start_sched:
            if should_backfill_today(conn):
                run_crawl(conn)          # 启动补跑当日缺失
                scorer.start_scoring_thread(db_path, cfg)  # 入库后对新话题打分
            sched = start_scheduler(db_path, cfg)
        yield
        if sched:
            sched.shutdown()

    app = FastAPI(title="播客工厂工作台", lifespan=lifespan)
    app.add_middleware(SessionMiddleware, secret_key=get_secret(cfg))
    app.state.db = conn
    app.state.db_path = db_path
    app.state.cfg = cfg
    app.include_router(auth.router)
    app.include_router(topics_api.router)
    app.include_router(crawl_api.router)
    app.include_router(scores_api.router)
    app.include_router(studio_api.router)
    return app


app = create_app()
