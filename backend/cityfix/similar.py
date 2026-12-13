"""Find open reports that probably describe the same problem as a report being written."""
from functools import lru_cache
import math

from fastapi import APIRouter, HTTPException

from .domain import CATEGORIES, issue_payloads, valid_voter_id
from .ml import classifier
from .schemas import SimilarIn

router = APIRouter()

EARTH_RADIUS_M = 6371000
MAX_RESULTS = 5
# A report from another category is shown only when its text is this similar AND the category model
# puts both texts in the same topic. Similarity alone is not enough: character n-grams measure shared
# letters, so "Яма у подъезда" and "Мусор у подъезда" score 0.78 just because of the place words.
CROSS_CATEGORY_SIMILARITY = 0.45
DISTANCE_WEIGHT = 0.6
TEXT_WEIGHT = 0.4


def local_xy(origin, point):
    """Metres east/north of `origin`. Over a few hundred metres the flat-earth error is negligible."""
    lat0, lon0 = origin
    lat, lon = point
    x = math.radians(lon - lon0) * math.cos(math.radians(lat0)) * EARTH_RADIUS_M
    y = math.radians(lat - lat0) * EARTH_RADIUS_M
    return x, y


def distance_to_segment(origin, start, end):
    ax, ay = local_xy(origin, start)
    bx, by = local_xy(origin, end)
    dx, dy = bx - ax, by - ay
    length_sq = dx * dx + dy * dy
    # Position of the closest point along the segment, clamped to its ends (0 = start, 1 = end).
    t = 0 if length_sq == 0 else max(0, min(1, -(ax * dx + ay * dy) / length_sq))
    return math.hypot(ax + t * dx, ay + t * dy)


def distance_to_issue(origin, issue):
    """Distance in metres from `origin` to the area the report covers, not just to its pin."""
    shape = issue.get("shape") or {}
    if shape.get("type") == "line":
        points = shape["points"]
        return min(distance_to_segment(origin, points[i], points[i + 1]) for i in range(len(points) - 1))
    pin = math.hypot(*local_xy(origin, (issue["latitude"], issue["longitude"])))
    if shape.get("type") == "circle":
        return max(0.0, pin - shape["radius"])
    return pin


@lru_cache(maxsize=1)
def text_vectorizer():
    # Fitted once on the ML dataset so word-piece weights reflect typical city-report language.
    from sklearn.feature_extraction.text import TfidfVectorizer
    texts, _, _ = classifier.load_dataset()
    return TfidfVectorizer(lowercase=True, analyzer="char_wb", ngram_range=(2, 5), sublinear_tf=True).fit(texts)


def text_similarities(query, documents):
    """Cosine similarity (0..1) of the query to each document; zeros when it cannot be computed."""
    query = classifier.normalize(query)
    if not documents or len(query) < classifier.MIN_TEXT_LENGTH or not classifier.available():
        return [0.0] * len(documents)
    vectorizer = text_vectorizer()
    # TF-IDF rows are L2-normalized, so the dot product is the cosine similarity.
    scores = vectorizer.transform(documents) @ vectorizer.transform([query]).T
    return [float(value) for value in scores.toarray().ravel()]


def topic(text):
    suggestion = classifier.suggest(text)
    return suggestion["category"]["label"] if suggestion else None


def find_similar(latitude, longitude, category, text, radius, voter_id=None):
    origin = (latitude, longitude)
    nearby = []
    for issue in issue_payloads(voter_id):
        if issue["status"] == "Resolved":
            continue
        distance = distance_to_issue(origin, issue)
        if distance <= radius:
            nearby.append((issue, distance))

    documents = [f"{issue['title']}. {issue['description']}" for issue, _ in nearby]
    similarities = text_similarities(text, documents)
    query_topic = None
    results = []
    for (issue, distance), document, similarity in zip(nearby, documents, similarities):
        same_category = issue["category"] == category
        if not same_category:
            if similarity < CROSS_CATEGORY_SIMILARITY:
                continue
            query_topic = query_topic or topic(text)
            if query_topic is None or topic(document) != query_topic:
                continue
        score = DISTANCE_WEIGHT * (1 - distance / radius) + TEXT_WEIGHT * similarity
        results.append({
            "id": issue["id"],
            "title": issue["title"],
            "category": issue["category"],
            "status": issue["status"],
            "latitude": issue["latitude"],
            "longitude": issue["longitude"],
            "seen_count": issue["seen_count"],
            "user_seen": issue["user_seen"],
            "same_category": same_category,
            "distance_m": round(distance),
            "text_similarity": round(similarity, 2),
            "score": round(score, 3),
        })
    results.sort(key=lambda item: (-item["score"], item["distance_m"], item["id"]))
    return results[:MAX_RESULTS]


@router.post("/api/issues/similar")
def similar_issues(data: SimilarIn):
    # POST rather than GET so that report text never ends up in URLs or access logs.
    if data.category not in CATEGORIES:
        raise HTTPException(400, "Invalid category")
    if data.voter_id and not valid_voter_id(data.voter_id):
        raise HTTPException(422, "Invalid voter ID")
    text = f"{data.title.strip()}. {data.description.strip()}".strip(". ")
    return find_similar(data.latitude, data.longitude, data.category, text, data.radius, data.voter_id)
