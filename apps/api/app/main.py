from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from . import config
from .db import init_db
from .jobs import manager as job_manager
from .plugins import load_plugins
from .routes import auth as auth_routes, cases, jobs as job_routes, notes, plugins as plugin_routes, reports, tools as tool_routes, views


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    load_plugins()
    job_manager.start()  # also marks jobs orphaned by a previous run as failed
    yield
    await job_manager.shutdown()


app = FastAPI(title="OSINT Platform", version="0.1.0", lifespan=lifespan)
app.middleware("http")(auth_routes.auth_middleware)  # every /api route needs a session (ADR 0005)
app.include_router(auth_routes.router)
app.include_router(cases.router)
app.include_router(plugin_routes.router)
app.include_router(job_routes.router)
app.include_router(notes.router)
app.include_router(reports.router)
app.include_router(views.router)
app.include_router(tool_routes.router)


@app.get("/api/v1/health")
def health():
    return {"status": "ok"}


if config.WEB_DIST.exists():  # production: serve the compiled frontend from the same process
    app.mount("/assets", StaticFiles(directory=config.WEB_DIST / "assets"), name="assets")

    @app.get("/{path:path}")
    def spa(path: str):
        f = config.WEB_DIST / path
        return FileResponse(f if path and f.is_file() else config.WEB_DIST / "index.html")
