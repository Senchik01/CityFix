"""SQLite connection management and schema initialization."""
from contextlib import contextmanager
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import sqlite3

ROOT = Path(__file__).resolve().parent.parent
DB_PATH = Path(os.environ.get("CITYFIX_DB", ROOT / "cityfix.sqlite3"))
UPLOADS = Path(os.environ.get("CITYFIX_UPLOADS", ROOT / "uploads"))
UPLOADS.mkdir(parents=True, exist_ok=True)


@contextmanager
def connect():
    connection = sqlite3.connect(DB_PATH)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    try:
        yield connection
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


def init_db():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    with connect() as connection:
        connection.execute("""CREATE TABLE IF NOT EXISTS issues (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            description TEXT NOT NULL,
            category TEXT NOT NULL,
            latitude REAL NOT NULL,
            longitude REAL NOT NULL,
            status TEXT NOT NULL DEFAULT 'New',
            image_url TEXT,
            shape TEXT,
            created_at TEXT NOT NULL
        )""")
        columns = [row["name"] for row in connection.execute("PRAGMA table_info(issues)")]
        if "shape" not in columns:
            connection.execute("ALTER TABLE issues ADD COLUMN shape TEXT")
        if "urgent" not in columns:
            connection.execute("ALTER TABLE issues ADD COLUMN urgent INTEGER NOT NULL DEFAULT 0")
        if "urgency_source" not in columns:
            # Who set the flag: model, rules, model+rules, or admin (a manual override).
            connection.execute("ALTER TABLE issues ADD COLUMN urgency_source TEXT")
        connection.execute("""CREATE TABLE IF NOT EXISTS confirmations (
            issue_id INTEGER NOT NULL REFERENCES issues(id) ON DELETE CASCADE,
            voter_id TEXT NOT NULL,
            kind TEXT NOT NULL CHECK(kind IN ('seen', 'fixed')),
            created_at TEXT NOT NULL,
            PRIMARY KEY(issue_id, voter_id, kind)
        )""")
        connection.execute("""CREATE TABLE IF NOT EXISTS status_history (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            issue_id INTEGER NOT NULL REFERENCES issues(id) ON DELETE CASCADE,
            status TEXT NOT NULL,
            changed_at TEXT NOT NULL,
            photo_url TEXT
        )""")
        connection.execute("""CREATE TABLE IF NOT EXISTS follows (
            issue_id INTEGER NOT NULL REFERENCES issues(id) ON DELETE CASCADE,
            voter_id TEXT NOT NULL,
            created_at TEXT NOT NULL,
            PRIMARY KEY(issue_id, voter_id)
        )""")
        connection.execute("""CREATE TABLE IF NOT EXISTS comments (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            issue_id INTEGER NOT NULL REFERENCES issues(id) ON DELETE CASCADE,
            voter_id TEXT NOT NULL,
            body TEXT NOT NULL,
            created_at TEXT NOT NULL
        )""")
        connection.execute("""CREATE TABLE IF NOT EXISTS duplicate_links (
            issue_id INTEGER NOT NULL REFERENCES issues(id) ON DELETE CASCADE,
            duplicate_issue_id INTEGER NOT NULL REFERENCES issues(id) ON DELETE CASCADE,
            created_at TEXT NOT NULL,
            PRIMARY KEY(issue_id, duplicate_issue_id),
            CHECK(issue_id < duplicate_issue_id)
        )""")
        connection.execute("CREATE INDEX IF NOT EXISTS status_history_by_issue ON status_history(issue_id, id)")
        connection.execute("CREATE INDEX IF NOT EXISTS follows_by_voter ON follows(voter_id, issue_id)")
        connection.execute("CREATE INDEX IF NOT EXISTS comments_by_issue ON comments(issue_id, id)")
        connection.execute("CREATE INDEX IF NOT EXISTS duplicate_links_by_target ON duplicate_links(duplicate_issue_id, issue_id)")
        if connection.execute("SELECT COUNT(*) FROM issues").fetchone()[0] == 0:
            now = datetime.now(timezone.utc).isoformat()
            connection.executemany("""INSERT INTO issues
              (title,description,category,latitude,longitude,status,image_url,shape,created_at)
              VALUES (?,?,?,?,?,?,?,?,?)""", [
                ("Broken streetlight", "A streetlight has stopped working near the crossing.", "Lighting", 43.2382, 76.9451, "New", None, None, now),
                ("Pothole on road", "Uneven road surface near the junction.", "Road", 43.2510, 76.9280, "In Progress", None,
                 json.dumps({"type": "line", "points": [[43.2510, 76.9280], [43.2512, 76.9300], [43.2515, 76.9325]]}), now),
                ("Overflowing bin", "Waste collection is needed here.", "Waste", 43.2450, 76.9560, "Resolved", None,
                 json.dumps({"type": "circle", "radius": 60}), now),
            ])
        connection.execute("""INSERT INTO status_history(issue_id, status, changed_at)
            SELECT i.id, i.status, i.created_at FROM issues i
            WHERE NOT EXISTS (
                SELECT 1 FROM status_history h WHERE h.issue_id = i.id
            )""")