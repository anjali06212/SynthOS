"""Admin routes to inspect and trigger the SynthOS RAG evaluation suite."""

from __future__ import annotations

import json

from fastapi import APIRouter, Depends

from config.auth import require_admin
from evals.run_evals import LATEST_REPORT_PATH, run_evaluation

router = APIRouter()


@router.get(
    "/evals/latest",
    summary="Fetch the latest RAG evaluation report",
)
async def get_latest_eval(_: dict = Depends(require_admin)):
    if not LATEST_REPORT_PATH.exists():
        return run_evaluation()
    return json.loads(LATEST_REPORT_PATH.read_text(encoding="utf-8"))


@router.post(
    "/evals/run",
    summary="Execute the SynthOS golden RAG evaluation suite",
)
async def trigger_eval_run(_: dict = Depends(require_admin)):
    return run_evaluation()
