"""Issue serialization, proximity grouping, and community signals."""
from datetime import datetime, timezone
import json
import math
import re

from .database import connect

CATEGORIES = {"Road", "Lighting", "Waste", "Sidewalk", "Other"}
URGENT_BONUS = 10


def as_issue(row):
    issue = dict(row)
    issue["shape"] = json.loads(issue["shape"]) if issue.get("shape") else None
    issue["urgent"] = bool(issue.get("urgent"))
    return issue


def valid_voter_id(voter_id):
    return bool(re.fullmatch(r"[a-zA-Z0-9_-]{16,80}", voter_id))


def distance_m(a, b):
    lat1, lon1 = math.radians(a["latitude"]), math.radians(a["longitude"])
    lat2, lon2 = math.radians(b["latitude"]), math.radians(b["longitude"])
    dlat, dlon = lat2 - lat1, lon2 - lon1
    value = math.sin(dlat / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlon / 2) ** 2
    value = min(1.0, max(0.0, value))
    return 6371000 * 2 * math.atan2(math.sqrt(value), math.sqrt(1 - value))


def nearby_groups(items, threshold_m, same_category=False):
    parents = list(range(len(items)))

    def root(index):
        while parents[index] != index:
            parents[index] = parents[parents[index]]
            index = parents[index]
        return index

    for left in range(len(items)):
        for right in range(left + 1, len(items)):
            if same_category and items[left]["category"] != items[right]["category"]:
                continue
            if distance_m(items[left], items[right]) <= threshold_m:
                parents[root(right)] = root(left)

    groups = {}
    for index, item in enumerate(items):
        groups.setdefault(root(index), []).append(item)
    return list(groups.values())


def linked_issue_ids(issue_id, connection):
    rows = connection.execute("SELECT issue_id, duplicate_issue_id FROM duplicate_links").fetchall()
    graph = {}
    for row in rows:
        left, right = row["issue_id"], row["duplicate_issue_id"]
        graph.setdefault(left, set()).add(right)
        graph.setdefault(right, set()).add(left)
    visited = set()
    pending = list(graph.get(issue_id, ()))
    while pending:
        current = pending.pop()
        if current == issue_id or current in visited:
            continue
        visited.add(current)
        pending.extend(graph.get(current, ()))
    return sorted(visited)


def issue_payloads(voter_id=None):
    with connect() as connection:
        issues = [as_issue(row) for row in connection.execute("SELECT * FROM issues ORDER BY id DESC")]
        counts = {}
        for row in connection.execute("SELECT issue_id, kind, COUNT(*) AS count FROM confirmations GROUP BY issue_id, kind"):
            counts[(row["issue_id"], row["kind"])] = row["count"]
        comment_counts = {row["issue_id"]: row["count"] for row in connection.execute(
            "SELECT issue_id, COUNT(*) AS count FROM comments GROUP BY issue_id"
        )}
        own = set()
        following = set()
        if voter_id:
            own = {(row["issue_id"], row["kind"]) for row in connection.execute(
                "SELECT issue_id, kind FROM confirmations WHERE voter_id=?", (voter_id,)
            )}
            following = {row["issue_id"] for row in connection.execute(
                "SELECT issue_id FROM follows WHERE voter_id=?", (voter_id,)
            )}
        links = connection.execute("SELECT issue_id, duplicate_issue_id FROM duplicate_links").fetchall()

    linked_graph = {}
    for row in links:
        left, right = row["issue_id"], row["duplicate_issue_id"]
        linked_graph.setdefault(left, set()).add(right)
        linked_graph.setdefault(right, set()).add(left)

    now = datetime.now(timezone.utc)
    for issue in issues:
        issue_id = issue["id"]
        issue["seen_count"] = counts.get((issue_id, "seen"), 0)
        issue["fixed_count"] = counts.get((issue_id, "fixed"), 0)
        issue["user_seen"] = (issue_id, "seen") in own
        issue["user_fixed"] = (issue_id, "fixed") in own
        issue["user_following"] = issue_id in following
        issue["comment_count"] = comment_counts.get(issue_id, 0)
        created = datetime.fromisoformat(issue["created_at"])
        if created.tzinfo is None:
            created = created.replace(tzinfo=timezone.utc)
        issue["open_days"] = max(0, (now - created).days)
        issue["priority_score"] = (
            issue["seen_count"] * 2 + min(issue["open_days"], 30) + (URGENT_BONUS if issue["urgent"] else 0)
            if issue["status"] != "Resolved" else 0
        )
        issue["duplicate_group_id"] = None
        issue["duplicate_count"] = 1
        issue["linked_issue_ids"] = []

    for issue in issues:
        pending = list(linked_graph.get(issue["id"], ()))
        visited = set()
        while pending:
            current = pending.pop()
            if current == issue["id"] or current in visited:
                continue
            visited.add(current)
            pending.extend(linked_graph.get(current, ()))
        issue["linked_issue_ids"] = sorted(visited)
        issue["linked_group_id"] = min({issue["id"], *visited}) if visited else None

    for group in nearby_groups(issues, 150, same_category=True):
        if len(group) < 2:
            continue
        group_id = min(issue["id"] for issue in group)
        for issue in group:
            issue["duplicate_group_id"] = group_id
            issue["duplicate_count"] = len(group)
    return issues