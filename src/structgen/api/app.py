"""FastAPI 应用。默认同时托管前端构建产物（web/dist）。"""

from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from structgen import PROJECT_ROOT, __version__, load_config, load_dotenv_if_present
from structgen.api.routes import RUNS_DIR, router


def create_app() -> FastAPI:
    load_dotenv_if_present()
    app = FastAPI(title="structgen", version=__version__, description="一句话生成承重结构")
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.include_router(router, prefix="/api")

    RUNS_DIR.mkdir(parents=True, exist_ok=True)
    app.mount("/runs", StaticFiles(directory=str(RUNS_DIR)), name="runs")

    dist = Path(load_config().get("run", {}).get("web_dist", PROJECT_ROOT / "web" / "dist"))
    if dist.exists():
        app.mount("/", StaticFiles(directory=str(dist), html=True), name="web")
    return app


app = create_app()
