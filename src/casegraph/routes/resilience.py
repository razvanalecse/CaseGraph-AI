"""Unexpected situations, run live on temporary copies of demo cases (the jury page)."""
from __future__ import annotations

from fastapi import APIRouter, HTTPException

from casegraph import resilience

router = APIRouter()


@router.get("/api/resilience")
def resilience_catalogue():
    return resilience.catalogue()


@router.post("/api/resilience/{scenario_id}")
def resilience_run(scenario_id: str):
    if scenario_id not in resilience.BY_ID:
        raise HTTPException(404, "scenariu necunoscut")
    return resilience.run(scenario_id)
