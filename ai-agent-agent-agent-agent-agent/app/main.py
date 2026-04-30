from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI, File, Form, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.config import BASE_DIR
from app.file_parser import parse_upload
from app.models import AnalyzePayload, PipelineResult, TargetPlatform
from app.orchestrator import ListingComplianceOrchestrator
from app.policies import list_platforms
from app.utils import normalize_locale


app = FastAPI(
    title="AI 商品上架与合规审核 Agent",
    version="1.0.0",
    description="Multi-agent product listing generation and compliance review service.",
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

STATIC_DIR = BASE_DIR / "static"
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
orchestrator = ListingComplianceOrchestrator()


@app.get("/")
async def index() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/api/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/api/platforms")
async def platforms() -> list[dict[str, str]]:
    return list_platforms()


@app.post("/api/analyze", response_model=PipelineResult)
async def analyze_uploads(
    platform: TargetPlatform = Form(TargetPlatform.amazon_us),
    locales: str = Form("en-US,zh-CN"),
    target_audience: str = Form("general ecommerce shopper"),
    notes: str = Form(""),
    files: list[UploadFile] | None = File(None),
) -> PipelineResult:
    assets = []
    for file in files or []:
        if file.filename:
            assets.append(await parse_upload(file))

    payload = AnalyzePayload(
        platform=platform,
        locales=_split_locales(locales),
        target_audience=target_audience,
        notes=notes,
        assets=assets,
    )
    return await orchestrator.run(payload)


@app.post("/api/analyze-json", response_model=PipelineResult)
async def analyze_json(payload: AnalyzePayload) -> PipelineResult:
    payload.locales = [normalize_locale(locale) for locale in payload.locales]
    return await orchestrator.run(payload)


def _split_locales(value: str) -> list[str]:
    locales = [normalize_locale(part.strip()) for part in value.split(",") if part.strip()]
    return locales or ["en-US"]


@app.get("/{full_path:path}")
async def spa_fallback(full_path: str) -> FileResponse:
    path = (STATIC_DIR / full_path).resolve()
    if path.is_file() and STATIC_DIR.resolve() in path.parents:
        return FileResponse(path)
    return FileResponse(STATIC_DIR / "index.html")
