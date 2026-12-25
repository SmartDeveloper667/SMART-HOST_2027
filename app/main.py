from pathlib import Path
import os

from fastapi import FastAPI
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles

BASE_DIR = Path(__file__).resolve().parent
APP_NAME = os.getenv("APP_NAME", "SMART HOST")
OWNER_LABEL = os.getenv("OWNER_LABEL", "SMART BOY")

app = FastAPI(title=APP_NAME, version="0.1.0")
app.mount("/static", StaticFiles(directory=BASE_DIR / "static"), name="static")


@app.get("/health")
async def health():
    return {"status": "ok", "service": APP_NAME}


@app.get("/", response_class=HTMLResponse)
async def dashboard():
    page = (BASE_DIR / "templates" / "index.html").read_text(encoding="utf-8")
    return page.replace("{{APP_NAME}}", APP_NAME).replace("{{OWNER_LABEL}}", OWNER_LABEL)
