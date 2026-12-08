"""Community participation, duplicate coordination, and trend endpoints."""
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Query

from .database import connect
from .domain import linked_issue_ids, valid_voter_id
from .schemas import CommentIn, VoterIn
from .security import require_admin

router = APIRouter()


def require_valid_voter(voter_id):
    if not valid_voter_id(voter_id):
        raise HTTPException(422, "Invalid voter ID")


@router.get("/api/follows")
def list_follows(voter_id: str = Query(..., min_length=16, max_length=80)):
    require_valid_voter(voter_id)
    with connect() as connection:
        rows = connection.execute("SELECT issue_id FROM follows WHERE voter_id=? ORDER BY issue_id", (voter_id,))
        return [row["issue_id"] for row in rows]


@router.get("/api/updates")
def followed_updates(voter_id: str = Query(..., min_length=16, max_length=80)):
    require_valid_voter(voter_id)
    with connect() as connection:
        followed = connection.execute(
            "SELECT i.id, i.title FROM follows f JOIN issues i ON i.id=f.issue_id WHERE f.voter_id=?",
            (voter_id,),
        ).fetchall()
        events = []
        for issue in followed:
            for row in connection.execute(
                "SELECT status, changed_at FROM status_history WHERE issue_id=? ORDER BY id",
                (issue["id"],),
            ):
                events.append({"type": "status", "issue_id": issue["id"], "title": issue["title"],
                               "status": row["status"], "created_at": row["changed_at"]})
            for row in connection.execute(
                "SELECT body, created_at FROM comments WHERE issue_id=? ORDER BY id",
                (issue["id"],),
            ):
                events.append({"type": "comment", "issue_id": issue["id"], "title": issue["title"],
                               "body": row["body"], "created_at": row["created_at"]})
    return sorted(events, key=lambda event: event["created_at"], reverse=True)


@router.put("/api/issues/{issue_id}/follow")
def follow_issue(issue_id: int, data: VoterIn):
    require_valid_voter(data.voter_id)
    with connect() as connection:
        if not connection.execute("SELECT 1 FROM issues WHERE id=?", (issue_id,)).fetchone():
            raise HTTPException(404, "Issue not found")
        connection.execute(
            "INSERT OR IGNORE INTO follows(issue_id, voter_id, created_at) VALUES(?,?,?)",
            (issue_id, data.voter_id, datetime.now(timezone.utc).isoformat()),
        )
    return {"following": True}


@router.delete("/api/issues/{issue_id}/follow")
def unfollow_issue(issue_id: int, voter_id: str = Query(..., min_length=16, max_length=80)):
    require_valid_voter(voter_id)
    with connect() as connection:
        if not connection.execute("SELECT 1 FROM issues WHERE id=?", (issue_id,)).fetchone():
            raise HTTPException(404, "Issue not found")
        connection.execute("DELETE FROM follows WHERE issue_id=? AND voter_id=?", (issue_id, voter_id))
    return {"following": False}


@router.get("/api/issues/{issue_id}/comments")
def list_comments(issue_id: int):
    with connect() as connection:
        if not connection.execute("SELECT 1 FROM issues WHERE id=?", (issue_id,)).fetchone():
            raise HTTPException(404, "Issue not found")
        rows = connection.execute(
            "SELECT id, issue_id, body, created_at FROM comments WHERE issue_id=? ORDER BY id",
            (issue_id,),
        )
        return [dict(row) for row in rows]


@router.post("/api/issues/{issue_id}/comments", status_code=201)
def create_comment(issue_id: int, data: CommentIn):
    require_valid_voter(data.voter_id)
    body = data.body.strip()
    if not body:
        raise HTTPException(422, "Comment cannot be empty")
    created_at = datetime.now(timezone.utc).isoformat()
    with connect() as connection:
        if not connection.execute("SELECT 1 FROM issues WHERE id=?", (issue_id,)).fetchone():
            raise HTTPException(404, "Issue not found")
        cursor = connection.execute(
            "INSERT INTO comments(issue_id, voter_id, body, created_at) VALUES(?,?,?,?)",
            (issue_id, data.voter_id, body, created_at),
        )
        comment_id = cursor.lastrowid
        row = connection.execute(
            "SELECT id, issue_id, body, created_at FROM comments WHERE id=?", (comment_id,)
        ).fetchone()
        return dict(row)


@router.delete("/api/issues/{issue_id}/comments/{comment_id}", dependencies=[Depends(require_admin)])
def delete_comment(issue_id: int, comment_id: int):
    with connect() as connection:
        cursor = connection.execute("DELETE FROM comments WHERE id=? AND issue_id=?", (comment_id, issue_id))
        if cursor.rowcount == 0:
            raise HTTPException(404, "Comment not found")
    return {"ok": True}


@router.post("/api/admin/issues/{issue_id}/duplicates/{duplicate_id}", dependencies=[Depends(require_admin)])
def link_duplicates(issue_id: int, duplicate_id: int):
    if issue_id == duplicate_id:
        raise HTTPException(400, "A report cannot be linked to itself")
    with connect() as connection:
        issues = connection.execute(
            "SELECT id, category, status FROM issues WHERE id IN (?,?)", (issue_id, duplicate_id)
        ).fetchall()
        if len(issues) != 2:
            raise HTTPException(404, "Issue not found")
        by_id = {issue["id"]: issue for issue in issues}
        if by_id[issue_id]["category"] != by_id[duplicate_id]["category"]:
            raise HTTPException(409, "Linked reports must have the same category")
        left, right = sorted((issue_id, duplicate_id))
        connection.execute(
            "INSERT OR IGNORE INTO duplicate_links(issue_id, duplicate_issue_id, created_at) VALUES(?,?,?)",
            (left, right, datetime.now(timezone.utc).isoformat()),
        )
        component = [issue_id, *linked_issue_ids(issue_id, connection)]
        shared_status = by_id[issue_id]["status"]
        changed_at = datetime.now(timezone.utc).isoformat()
        for linked_id in component:
            current = connection.execute("SELECT status FROM issues WHERE id=?", (linked_id,)).fetchone()
            if current["status"] != shared_status:
                connection.execute("UPDATE issues SET status=? WHERE id=?", (shared_status, linked_id))
                connection.execute(
                    "INSERT INTO status_history(issue_id, status, changed_at) VALUES(?,?,?)",
                    (linked_id, shared_status, changed_at),
                )
        return {"linked_issue_ids": linked_issue_ids(issue_id, connection)}


@router.delete("/api/admin/issues/{issue_id}/duplicates/{duplicate_id}", dependencies=[Depends(require_admin)])
def unlink_duplicates(issue_id: int, duplicate_id: int):
    left, right = sorted((issue_id, duplicate_id))
    with connect() as connection:
        if not connection.execute("SELECT 1 FROM issues WHERE id=?", (issue_id,)).fetchone() or not connection.execute(
            "SELECT 1 FROM issues WHERE id=?", (duplicate_id,)
        ).fetchone():
            raise HTTPException(404, "Issue not found")
        cursor = connection.execute(
            "DELETE FROM duplicate_links WHERE issue_id=? AND duplicate_issue_id=?", (left, right)
        )
        if cursor.rowcount == 0:
            raise HTTPException(404, "Linked reports not found")
        return {"linked_issue_ids": linked_issue_ids(issue_id, connection)}


@router.get("/api/admin/analytics/trends", dependencies=[Depends(require_admin)])
def report_trends(weeks: int = Query(default=12, ge=1, le=52)):
    today = datetime.now(timezone.utc).date()
    current_monday = today - timedelta(days=today.weekday())
    first_monday = current_monday - timedelta(weeks=weeks - 1)
    starts = [first_monday + timedelta(weeks=offset) for offset in range(weeks)]
    categories = ("Road", "Lighting", "Waste", "Sidewalk", "Other")
    statuses = ("New", "Under Review", "In Progress", "Resolved")
    buckets = {
        start: {"week": start.isoformat(), "total": 0,
                "statuses": {status: 0 for status in statuses},
                "categories": {category: 0 for category in categories}}
        for start in starts
    }
    with connect() as connection:
        rows = connection.execute("SELECT category, status, created_at FROM issues")
        for row in rows:
            created = datetime.fromisoformat(row["created_at"])
            if created.tzinfo is None:
                created = created.replace(tzinfo=timezone.utc)
            week_start = created.astimezone(timezone.utc).date()
            week_start -= timedelta(days=week_start.weekday())
            bucket = buckets.get(week_start)
            if bucket:
                bucket["total"] += 1
                bucket["statuses"][row["status"]] += 1
                bucket["categories"][row["category"]] += 1
    return list(buckets.values())