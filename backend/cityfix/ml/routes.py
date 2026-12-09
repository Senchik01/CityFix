"""ML suggestion endpoint and the admin override for the urgency flag."""
from fastapi import APIRouter, Depends, HTTPException

from ..database import connect
from ..domain import issue_payloads
from ..schemas import SuggestIn, UrgencyUpdate
from ..security import require_admin
from . import classifier

router = APIRouter()


@router.post("/api/ml/suggest")
def suggest(data: SuggestIn):
    # POST rather than GET so that report text never ends up in URLs or access logs.
    text = f"{data.title.strip()}. {data.description.strip()}".strip(". ")
    return {"available": classifier.available(), "suggestion": classifier.suggest(text)}


@router.patch("/api/issues/{issue_id}/urgency", dependencies=[Depends(require_admin)])
def update_urgency(issue_id: int, payload: UrgencyUpdate):
    with connect() as connection:
        cursor = connection.execute(
            "UPDATE issues SET urgent=?, urgency_source='admin' WHERE id=?", (int(payload.urgent), issue_id)
        )
        if cursor.rowcount == 0:
            raise HTTPException(404, "Issue not found")
    return next(issue for issue in issue_payloads() if issue["id"] == issue_id)
