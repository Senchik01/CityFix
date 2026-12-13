"""CityFix API composition root. All statuses are simulated, not municipal updates."""
from contextlib import asynccontextmanager
from datetime import datetime, timezone
import json
import os
import secrets
from fastapi import Depends, FastAPI, File, Form, HTTPException, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from cityfix.community import router as community_router
from cityfix.database import UPLOADS, connect, init_db
from cityfix.domain import CATEGORIES, as_issue, issue_payloads, linked_issue_ids, nearby_groups, valid_voter_id
from cityfix.ml import classifier
from cityfix.ml.routes import router as ml_router
from cityfix.schemas import ConfirmationIn, LoginIn, StatusUpdate
from cityfix.security import admin_tokens, require_admin
from cityfix.similar import router as similar_router
from cityfix.uploads import parse_shape, save_image

STATUSES = {"New", "Under Review", "In Progress", "Resolved"}

ADMIN_PASSWORD = os.environ.get("CITYFIX_ADMIN_PASSWORD")


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    if classifier.available():
        classifier.models()  # train once at startup so the first suggestion is fast
    yield


app = FastAPI(title="CityFix API", version="0.2", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
    allow_headers=["*"],
)
app.mount("/uploads", StaticFiles(directory=UPLOADS), name="uploads")
app.include_router(community_router)
app.include_router(ml_router)
app.include_router(similar_router)


@app.post("/api/auth/login")
def login(data: LoginIn):
    if not ADMIN_PASSWORD:
        raise HTTPException(503, "Admin login is not configured")
    if not secrets.compare_digest(data.password.encode(), ADMIN_PASSWORD.encode()):
        raise HTTPException(401, "Wrong password")
    token = secrets.token_urlsafe(32)
    admin_tokens.add(token)
    return {"token": token, "role": "admin"}


@app.get("/api/auth/me")
def me(_: str = Depends(require_admin)):
    return {"role": "admin"}


@app.post("/api/auth/logout")
def logout(token: str = Depends(require_admin)):
    admin_tokens.discard(token)
    return {"ok": True}


@app.get("/api/health")
def health():
    return {"ok": True}


@app.get("/api/issues")
def list_issues(voter_id: str | None = Query(default=None, min_length=16, max_length=80)):
    if voter_id and not valid_voter_id(voter_id):
        raise HTTPException(422, "Invalid voter ID")
    return issue_payloads(voter_id)


@app.get("/api/hotspots")
def hotspots():
    open_confirmed = [issue for issue in issue_payloads() if issue["status"] != "Resolved" and issue["seen_count"]]
    result = []
    for group in nearby_groups(open_confirmed, 300):
        result.append({
            "latitude": sum(issue["latitude"] for issue in group) / len(group),
            "longitude": sum(issue["longitude"] for issue in group) / len(group),
            "issue_ids": [issue["id"] for issue in group],
            "report_count": len(group),
            "confirmations": sum(issue["seen_count"] for issue in group),
        })
    return sorted(result, key=lambda group: (group["confirmations"], group["report_count"]), reverse=True)


@app.get("/api/admin/review-queue", dependencies=[Depends(require_admin)])
def review_queue():
    queue = [issue for issue in issue_payloads() if issue["status"] != "Resolved"]
    return sorted(queue, key=lambda issue: (issue["priority_score"], issue["open_days"], -issue["id"]), reverse=True)


@app.get("/api/issues/{issue_id}/history")
def issue_history(issue_id: int):
    with connect() as c:
        exists = c.execute("SELECT 1 FROM issues WHERE id=?", (issue_id,)).fetchone()
        if not exists:
            raise HTTPException(404, "Issue not found")
        rows = c.execute(
            "SELECT status, changed_at, photo_url FROM status_history WHERE issue_id=? ORDER BY id",
            (issue_id,),
        )
        return [dict(row) for row in rows]


@app.put("/api/issues/{issue_id}/confirmations/{kind}")
def add_confirmation(issue_id: int, kind: str, data: ConfirmationIn):
    if kind not in {"seen", "fixed"}:
        raise HTTPException(400, "Confirmation must be seen or fixed")
    if not valid_voter_id(data.voter_id):
        raise HTTPException(422, "Invalid voter ID")
    with connect() as c:
        if not c.execute("SELECT 1 FROM issues WHERE id=?", (issue_id,)).fetchone():
            raise HTTPException(404, "Issue not found")
        c.execute(
            "INSERT OR IGNORE INTO confirmations(issue_id, voter_id, kind, created_at) VALUES(?,?,?,?)",
            (issue_id, data.voter_id, kind, datetime.now(timezone.utc).isoformat()),
        )
    return next(issue for issue in issue_payloads(data.voter_id) if issue["id"] == issue_id)


@app.delete("/api/issues/{issue_id}/confirmations/{kind}")
def remove_confirmation(
    issue_id: int,
    kind: str,
    voter_id: str = Query(..., min_length=16, max_length=80),
):
    if kind not in {"seen", "fixed"}:
        raise HTTPException(400, "Confirmation must be seen or fixed")
    if not valid_voter_id(voter_id):
        raise HTTPException(422, "Invalid voter ID")
    with connect() as c:
        if not c.execute("SELECT 1 FROM issues WHERE id=?", (issue_id,)).fetchone():
            raise HTTPException(404, "Issue not found")
        c.execute("DELETE FROM confirmations WHERE issue_id=? AND voter_id=? AND kind=?", (issue_id, voter_id, kind))
    return next(issue for issue in issue_payloads(voter_id) if issue["id"] == issue_id)


@app.post("/api/issues", status_code=201)
async def create_issue(
    title: str = Form(..., min_length=3, max_length=100),
    description: str = Form(..., min_length=5, max_length=2000),
    category: str = Form(...),
    latitude: float = Form(...),
    longitude: float = Form(...),
    image: UploadFile | None = File(None),
    shape: str | None = Form(None),
):
    if category not in CATEGORIES:
        raise HTTPException(400, "Invalid category")
    if len(title.strip()) < 3 or len(description.strip()) < 5:
        raise HTTPException(422, "Title or description is too short")
    if not (-90 <= latitude <= 90 and -180 <= longitude <= 180):
        raise HTTPException(400, "Invalid coordinates")
    shape_data = parse_shape(shape)

    suggestion = classifier.suggest(f"{title.strip()}. {description.strip()}")
    urgent = bool(suggestion and suggestion["urgency"]["urgent"])
    urgency_source = suggestion["urgency"]["source"] if urgent else None

    image_url = None
    if image and image.filename:
        image_url = await save_image(image)

    with connect() as c:
        cur = c.execute(
            """INSERT INTO issues(title,description,category,latitude,longitude,status,image_url,shape,created_at,
                                   urgent,urgency_source)
               VALUES(?,?,?,?,?,?,?,?,?,?,?)""",
            (
                title.strip(), description.strip(), category, latitude, longitude, "New", image_url,
                json.dumps(shape_data) if shape_data else None,
                datetime.now(timezone.utc).isoformat(), int(urgent), urgency_source,
            ),
        )
        issue_id = cur.lastrowid
        c.execute("INSERT INTO status_history(issue_id, status, changed_at) VALUES(?,?,?)",
                  (issue_id, "New", datetime.now(timezone.utc).isoformat()))
        return as_issue(c.execute("SELECT * FROM issues WHERE id=?", (issue_id,)).fetchone())


@app.patch("/api/issues/{issue_id}/status", dependencies=[Depends(require_admin)])
def update_status(issue_id: int, payload: StatusUpdate):
    if payload.status not in STATUSES:
        raise HTTPException(400, "Invalid status")
    with connect() as c:
        current = c.execute("SELECT status FROM issues WHERE id=?", (issue_id,)).fetchone()
        if not current:
            raise HTTPException(404, "Issue not found")
        linked_ids = [issue_id, *linked_issue_ids(issue_id, c)]
        changed_at = datetime.now(timezone.utc).isoformat()
        for linked_id in linked_ids:
            linked = c.execute("SELECT status FROM issues WHERE id=?", (linked_id,)).fetchone()
            if linked["status"] != payload.status:
                c.execute("INSERT INTO status_history(issue_id, status, changed_at) VALUES(?,?,?)",
                          (linked_id, payload.status, changed_at))
                c.execute("UPDATE issues SET status=? WHERE id=?", (payload.status, linked_id))
    return next(issue for issue in issue_payloads() if issue["id"] == issue_id)


@app.post("/api/issues/{issue_id}/resolution-photo", dependencies=[Depends(require_admin)])
async def add_resolution_photo(issue_id: int, image: UploadFile = File(...)):
    with connect() as c:
        issue = c.execute("SELECT status FROM issues WHERE id=?", (issue_id,)).fetchone()
        if not issue:
            raise HTTPException(404, "Issue not found")
        if issue["status"] != "Resolved":
            raise HTTPException(409, "Mark the report resolved before adding a resolution photo")
        photo_url = await save_image(image)
        c.execute("""UPDATE status_history SET photo_url=? WHERE id=(
            SELECT id FROM status_history WHERE issue_id=? AND status='Resolved' ORDER BY id DESC LIMIT 1
        )""", (photo_url, issue_id))
    return {"ok": True, "resolution_photo_url": photo_url}


@app.delete("/api/issues/{issue_id}", dependencies=[Depends(require_admin)])
def delete_issue(issue_id: int):
    with connect() as c:
        cur = c.execute("DELETE FROM issues WHERE id=?", (issue_id,))
        if cur.rowcount == 0:
            raise HTTPException(404, "Issue not found")
    return {"ok": True}
