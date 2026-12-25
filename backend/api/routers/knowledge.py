import uuid
from fastapi import APIRouter, HTTPException, Body, Depends
from sqlalchemy.orm import Session
from typing import Optional
from backend.knowledge.chroma_store import get_chroma_store
from backend.database.session import get_db
from backend.core.audit import AuditLogger
from backend.core.security import get_current_user

router = APIRouter(prefix="/knowledge", tags=["Knowledge & RAG Intelligence"])


@router.get("/runbooks")
async def list_runbooks():
    """Retrieve all real operational runbooks and indexed historical RCAs from ChromaDB it_runbooks."""
    chroma_store = get_chroma_store()
    return chroma_store.list_all_documents()


@router.post("/runbooks")
async def create_runbook(
    title: str = Body(..., embed=True),
    category: str = Body(default="infrastructure", embed=True),
    service_type: str = Body(default="service", embed=True),
    risk_level: str = Body(default="MEDIUM", embed=True),
    content: str = Body(..., embed=True),
    recommended_action: str = Body(default="reload_service", embed=True),
    verification_criteria: str = Body(default="Telemetry returns to baseline.", embed=True),
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    """Persist a new operational runbook into ChromaDB vector store."""
    if not title.strip() or not content.strip():
        raise HTTPException(status_code=400, detail="Title and content are required")

    chroma_store = get_chroma_store()
    runbook_id = f"runbook-{uuid.uuid4().hex[:8]}"
    created = chroma_store.add_runbook(
        runbook_id=runbook_id,
        title=title.strip(),
        category=category.strip(),
        service_type=service_type.strip(),
        risk_level=risk_level.strip(),
        content=content.strip(),
        recommended_action=recommended_action.strip(),
        verification_criteria=verification_criteria.strip()
    )

    AuditLogger.log_event(
        session=db,
        actor=current_user.get("username", "operator"),
        action="CREATE_RUNBOOK",
        target_type="RUNBOOK",
        target_id=runbook_id,
        details={"title": title, "category": category, "risk_level": risk_level}
    )
    return created


@router.post("/search")
async def search_knowledge(
    query: str = Body(..., embed=True),
    category: Optional[str] = Body(default=None, embed=True),
    n_results: int = Body(default=4, embed=True)
):
    """Perform semantic vector similarity search across IT runbooks and historical RCAs."""
    if not query.strip():
        raise HTTPException(status_code=400, detail="Query text cannot be empty")

    chroma_store = get_chroma_store()
    results = chroma_store.query_runbooks(query_text=query, n_results=n_results, category=category)
    return {
        "query": query,
        "results_count": len(results),
        "matches": results
    }


@router.post("/feedback")
async def record_runbook_feedback(
    runbook_id: str = Body(..., embed=True),
    success: bool = Body(..., embed=True),
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    """Record operator or validation feedback on whether a runbook resolved the incident."""
    chroma_store = get_chroma_store()
    try:
        updated = chroma_store.record_feedback(runbook_id=runbook_id, success=success)
    except KeyError as ke:
        raise HTTPException(status_code=404, detail=str(ke))

    AuditLogger.log_event(
        session=db,
        actor=current_user.get("username", "operator"),
        action="RECORD_RUNBOOK_FEEDBACK",
        target_type="RUNBOOK",
        target_id=runbook_id,
        details={"success": success, "effectiveness_rate": updated.get("effectiveness_rate")}
    )
    return updated
