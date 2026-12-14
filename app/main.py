from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from app.routers import health

app = FastAPI(title="Project-Web")
app.include_router(health.router, prefix="/api")
app.mount("/static", StaticFiles(directory=Path(__file__).resolve().parents[1] / "static"), name="static")
