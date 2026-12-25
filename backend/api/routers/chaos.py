import os
import json
import threading
from fastapi import APIRouter, Depends, HTTPException, Body
from sqlalchemy.orm import Session
from backend.database.session import get_db
from backend.database.models import ChaosExperiment
from backend.core.security import get_current_user
from chaos_lab.runner import chaos_runner
from evaluation.run_benchmark import run_comparative_benchmark

router = APIRouter(prefix="/chaos", tags=["Chaos Engineering & Research Evaluation"])

_CACHED_BENCHMARK = None
_BENCHMARK_LOCK = threading.Lock()
_BENCHMARK_CACHE_FILE = os.path.abspath("./data/benchmark_cache.json")


def _load_or_compute_benchmark(force_recompute: bool = False):
    global _CACHED_BENCHMARK
    with _BENCHMARK_LOCK:
        if not force_recompute and _CACHED_BENCHMARK is not None:
            return _CACHED_BENCHMARK
        if not force_recompute and os.path.exists(_BENCHMARK_CACHE_FILE):
            try:
                with open(_BENCHMARK_CACHE_FILE, "r", encoding="utf-8") as f:
                    _CACHED_BENCHMARK = json.load(f)
                    return _CACHED_BENCHMARK
            except Exception:
                pass
        res = run_comparative_benchmark(write_markdown=True)
        _CACHED_BENCHMARK = res
        try:
            os.makedirs(os.path.dirname(_BENCHMARK_CACHE_FILE), exist_ok=True)
            with open(_BENCHMARK_CACHE_FILE, "w", encoding="utf-8") as f:
                json.dump(res, f)
        except Exception:
            pass
        return res


@router.get("/scenarios")
def list_chaos_scenarios():
    """List supported isolated failure-testing scenarios (non-production test environment only)."""
    return {
        "source_type": "CONTROLLED_TEST_ENVIRONMENT",
        "scenarios": [
            {"id": sid, "description": desc}
            for sid, desc in chaos_runner.SCENARIOS.items()
        ]
    }


@router.get("/experiments")
def list_chaos_experiments(limit: int = 30, db: Session = Depends(get_db)):
    rows = db.query(ChaosExperiment).order_by(ChaosExperiment.started_at.desc()).limit(limit).all()
    return {
        "source_type": "CONTROLLED_TEST_ENVIRONMENT",
        "experiments": [
            {
                "id": r.id,
                "scenario": r.scenario,
                "target": r.target,
                "incident_id": r.incident_id,
                "status": r.status,
                "mttd_seconds": r.mttd_seconds,
                "mttr_seconds": r.mttr_seconds,
                "rca_summary": r.rca_summary,
                "recovery_verified": r.recovery_verified,
                "started_at": r.started_at.isoformat() if r.started_at else None,
                "completed_at": r.completed_at.isoformat() if r.completed_at else None,
            }
            for r in rows
        ]
    }


@router.post("/experiments/run")
async def run_chaos_experiment(
    scenario: str = Body(..., embed=True),
    target: str = Body(default="isolated-chaos-lab", embed=True),
    current_user: dict = Depends(get_current_user)
):
    try:
        return await chaos_runner.run_experiment(scenario=scenario, target=target)
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))
    except PermissionError as pe:
        raise HTTPException(status_code=403, detail=str(pe))


@router.post("/experiments/stop")
def stop_chaos_experiments(current_user: dict = Depends(get_current_user)):
    """Stop all active controlled chaos stress tasks cleanly."""
    return chaos_runner.stop_active()


@router.get("/benchmark")
def get_research_benchmark():
    return _load_or_compute_benchmark(force_recompute=False)


@router.post("/benchmark/run")
def execute_research_benchmark(current_user: dict = Depends(get_current_user)):
    return _load_or_compute_benchmark(force_recompute=True)
