# CityFix — Educational City Issue Reporting Web App

A classroom-only civic reporting prototype for a team of 4. Users can see demo issue pins on a map of Almaty, submit new problems (with optional photos), browse/filter reports, view a category dashboard, and change simulated statuses. **This is not connected to municipal agencies and does not submit official complaints.**

Community members can confirm “I see this too” or “This seems fixed,” follow reports, and post short updates. Admins can link same-category duplicates so status progress is shared, moderate comments, and review an explainable priority queue. The map supports optional geolocation and distance filtering; the dashboard includes weekly category and status trends. All participation signals and statuses are for classroom demonstration only.

## Tech stack

- Frontend: React 18 + Vite 5 + React Leaflet + CSS
- Backend: FastAPI + Python + SQLite
- Maps: OpenStreetMap tile service (requires internet to load map tiles; reports and database can work offline)
- Photo storage: `backend/uploads/` local directory (up to 5 MB)

## Project structure

```text
backend/
  main.py                 FastAPI composition root and core issue routes
  cityfix/
    database.py           SQLite connections, schema, and migrations
    domain.py             issue payloads, proximity groups, and scoring
    community.py          follows, updates, comments, duplicates, and trends API
    schemas.py            request payload validation
    security.py           demo admin-token validation
    uploads.py            photo and map-shape validation
  test_api.py             API and workflow tests
frontend/src/
  App.jsx                 application state and page composition
  components/             map, filters, report form/details, lists, and trends
  hooks/                  accessible modal focus management
  lib/                    API client and shared domain helpers
```

## Requirements

- Python 3.10–3.13
- Node.js 20+ and npm

## Run locally

Open two terminals in the project directory.

**Terminal 1 — API**

On macOS/Linux:

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
export CITYFIX_ADMIN_PASSWORD='replace-with-a-unique-local-password'
uvicorn main:app --reload --host 127.0.0.1 --port 8000
```

On Windows PowerShell:

```powershell
cd backend
py -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
$env:CITYFIX_ADMIN_PASSWORD = "replace-with-a-unique-local-password"
uvicorn main:app --reload --host 127.0.0.1 --port 8000
```

**Terminal 2 — React UI**

```bash
cd frontend
npm install
npm run dev
```

Open **http://localhost:5173**. API docs are at **http://localhost:8000/docs**.

The SQLite database is auto-created and seeded with 3 sample issues on first run.

## Demo flow

1. Open Map and inspect pins with different statuses.
2. Click **Report an issue**. Enter title, description, category, click on the location picker map and optionally choose a photo.
3. Click **Submit report**. See it on the map.
4. Open a report to confirm it, follow it, or add a community update; visit **Following** to see followed reports and their status/comment feed.
5. Use **Use my location** to center the map and enable distance filtering (location stays in the browser).
6. Log in as admin, link same-category duplicates from a report’s details, and change status to see linked reports progress together.
7. Review or remove community updates, then open the **Review queue** and inspect priority scores and status timelines.
8. Visit **Dashboard** to explore weekly report trends, categories, and confirmed unresolved hotspots.

## API

- `GET /api/health`
- `GET /api/issues`
- `GET /api/hotspots`
- `GET /api/follows?voter_id=...`, `GET /api/updates?voter_id=...`
- `POST /api/issues` (multipart form)
- `PUT` / `DELETE` `/api/issues/{id}/confirmations/{seen|fixed}` (one vote of each type per browser ID)
- `PUT` / `DELETE` `/api/issues/{id}/follow`
- `GET` / `POST` `/api/issues/{id}/comments`; admin `DELETE` `/api/issues/{id}/comments/{comment_id}`
- Admin `POST` / `DELETE` `/api/admin/issues/{id}/duplicates/{duplicate_id}` (same-category reports)
- Admin `GET /api/admin/analytics/trends?weeks=12`
- `GET /api/issues/{id}/history`
- `GET /api/admin/review-queue` (admin)
- `POST /api/auth/login`, `GET /api/auth/me`, `POST /api/auth/logout`
- `PATCH /api/issues/{id}/status` (admin; JSON `{ "status": "Resolved" }`)
- `POST /api/issues/{id}/resolution-photo` (admin; only after marking the report Resolved)
- `DELETE /api/issues/{id}` (admin)

## Team division

1. Frontend: page components and responsive UI.
2. Backend: API and validation.
3. Database + maps: SQLite integration and map behavior.
4. Dashboard + testing: charts/stats, QA, demo script.

## Important limitations

- This remains a classroom prototype, not a municipal service. Browser IDs used for confirmations and follows can be reset or spoofed; comments are anonymous and admin-moderated. Treat community signals, duplicate links, trends, hotspots, priority scores, and statuses as unverified demo data, not proof or official action.
- Creating reports and comments is open. Status changes, deletion, duplicate linking, and comment moderation require the admin password configured with `CITYFIX_ADMIN_PASSWORD`. Admin tokens are held in memory and there is no login rate limiting, so **never expose the backend publicly** without production-grade authentication, authorization, stricter upload controls, and security review.
- Geolocation is optional, requires browser permission, and is used only to center/filter the current page; it is not uploaded or persisted by the app.
- Map tiles are loaded from OSM online by default. For a truly offline presentation, set up an appropriately licensed offline map tile source or use screenshots as a fallback; do not bulk-download OSM public tiles.
- `backend/cityfix.sqlite3` and `backend/uploads/` contain local demo data and are intentionally excluded from Git.
- Only use invented demonstration reports or obtain consent for real-world images/locations.

## Tests

From `backend`, with virtual environment active:

```bash
pytest -q
```
