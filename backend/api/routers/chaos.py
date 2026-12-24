from fastapi import APIRouter, Depends, HTTPException, Body
from sqlalchemy.orm import Session
from backend.database.session import get_db
from backend.database.models import ChaosExperiment
from backend.core.security import get_current_user
from chaos_lab.runner import chaos_runner
from evaluation.run_benchmark import run_comparative_benchmark

router = APIRouter(prefix="/chaos", tags=["Chaos Engineering & Research Evaluation"])

_CACHED_BENCHMARK = None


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


@router.get("/benchmark")
def get_research_benchmark():
    global _CACHED_BENCHMARK
    if _CACHED_BENCHMARK is None:
        _CACHED_BENCHMARK = run_comparative_benchmark(write_markdown=True)
    return _CACHED_BENCHMARK


@router.post("/benchmark/run")
def execute_research_benchmark(current_user: dict = Depends(get_current_user)):
    global _CACHED_BENCHMARK
    _CACHED_BENCHMARK = run_comparative_benchmark(write_markdown=True)
    return _CACHED_BENCHMARK
