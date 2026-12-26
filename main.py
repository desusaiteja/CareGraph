"""CareGraph: graph-powered check-ins for older adults."""

import json
import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from app.config import settings
from app.graph_db import close_driver
from app.routers import dashboard, demo, maintenance

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
logging.getLogger("httpx").setLevel(logging.WARNING)


@asynccontextmanager
async def lifespan(app: FastAPI):
    yield
    close_driver()


app = FastAPI(title="CareGraph", version="2.0.0", lifespan=lifespan,
              docs_url="/api/docs", openapi_url="/api/openapi.json", redoc_url=None)
app.include_router(dashboard.router)
app.include_router(demo.router)
app.include_router(maintenance.router)

ROOT = Path(__file__).parent

# On Vercel the CDN serves public/ and adds the headers in vercel.json. Locally, this does.
if not settings.on_vercel:
    local_headers = json.loads((ROOT / "vercel.json").read_text())["headers"][0]["headers"]

    @app.middleware("http")
    async def add_vercel_headers(request, call_next):
        response = await call_next(request)
        for header in local_headers:
            response.headers.setdefault(header["key"], header["value"])
        return response

    app.mount("/", StaticFiles(directory=ROOT / "public", html=True), name="public")


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("main:app", host="127.0.0.1", port=8000, reload=True)
