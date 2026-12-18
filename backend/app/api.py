"""HTTP API used by the dashboard frontend."""
from __future__ import annotations

import io
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

from pydantic import BaseModel
from fastapi import FastAPI, File, HTTPException, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware

from .analysis import analyze_with_warnings, parse_now
from .attention import router as attention_router
from .config import get_settings
from .draft_safety import detect_language
from .drafts import blocked_result, generate

@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    # Read settings once at startup so a bad value (e.g. URGENT_SLA_BUSINESS_HOURS=abc) stops the
    # server instead of failing every request (spec 04, decision 16).
    get_settings()
    yield


app = FastAPI(title="Bazarcheh Support Triage", version="0.3.0", lifespan=lifespan)
app.include_router(attention_router)  # POST /api/attention-times (spec 07): no LLM, by construction

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


# Spec 05, decision 11: LLM time per upload, kept under nginx's proxy_read_timeout (120 s).
DASHBOARD_LLM_BUDGET_SECONDS = 90.0


@app.post("/api/analyze")
async def analyze_upload(
    file: UploadFile = File(...),
    now: str | None = Query(default=None, description="ISO-8601 UTC timestamp"),
) -> dict[str, Any]:
    content = await file.read()
    if not content:
        raise HTTPException(status_code=400, detail="uploaded file is empty")
    try:
        reference_time = parse_now(now)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=f"invalid 'now': {exc}") from exc
    try:
        # No draft prefetch: drafts are made only when Sara clicks (brief; spec 05, decision 19).
        report, warnings = analyze_with_warnings(
            io.BytesIO(content), now=reference_time, include_details=True, llm_budget_seconds=DASHBOARD_LLM_BUDGET_SECONDS
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    report["warnings"] = warnings  # always present, possibly empty (spec 02)
    return report


class DraftRequest(BaseModel):
    message_id: str
    customer_id: str | None = None  # accepted for the contract, never used or sent to the LLM
    subject: str | None = None
    body: str | None = None


@app.post("/api/draft")
def draft_reply(req: DraftRequest) -> dict[str, Any]:
    """Always 200 with the contract's five keys (spec 06): a safe draft, or blocked with the reasons.

    Sync on purpose: FastAPI runs it in a worker thread, so a slow LLM (bounded by
    LLM_DRAFT_TIMEOUT_SECONDS) never blocks other requests.
    """
    try:
        return generate(req.message_id, req.subject, req.body)
    except Exception:  # catch-all: no exception text reaches the client (decision 18)
        try:
            language = detect_language(req.subject, req.body)
        except Exception:
            language = "fa"
        return blocked_result(req.message_id, language, "internal_error")
