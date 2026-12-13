"""Tests for POST /api/issues/similar: finding open reports that likely describe the same problem.

Every test works around its own far-away origin so that reports created by other tests
(the database is shared within a test run) never fall inside its search radius.
"""
import itertools
import json

import pytest

from cityfix.ml import classifier
from test_api import admin_headers, client  # noqa: F401  (pytest fixture)

METRES_PER_DEGREE = 6371000 * 3.141592653589793 / 180
_origins = itertools.count()


@pytest.fixture()
def origin():
    # On the equator a degree of longitude and of latitude are both METRES_PER_DEGREE long.
    return 0.0, -170.0 + next(_origins) * 0.5


def shifted(point, north_m=0.0, east_m=0.0):
    return point[0] + north_m / METRES_PER_DEGREE, point[1] + east_m / METRES_PER_DEGREE


def create(client, point, title="Яма на дороге", category="Road", description="Глубокая яма, машины объезжают.",
           shape=None):
    data = {"title": title, "description": description, "category": category,
            "latitude": str(point[0]), "longitude": str(point[1])}
    if shape:
        data["shape"] = json.dumps(shape)
    response = client.post("/api/issues", data=data)
    assert response.status_code == 201, response.text
    return response.json()


def search(client, point, category="Road", title="", description="", **extra):
    response = client.post("/api/issues/similar", json={
        "latitude": point[0], "longitude": point[1], "category": category,
        "title": title, "description": description, **extra,
    })
    assert response.status_code == 200, response.text
    return response.json()


def ids(results):
    return [item["id"] for item in results]


# --- Boundary values: the 150 m radius, measured to the area a report covers. ---

def test_point_report_just_inside_radius_is_found(client, origin):
    inside = create(client, shifted(origin, north_m=149))
    results = search(client, origin)
    assert ids(results) == [inside["id"]]
    assert results[0]["distance_m"] == 149


def test_point_report_just_outside_radius_is_not_found(client, origin):
    create(client, shifted(origin, north_m=151))
    assert search(client, origin) == []


def test_circle_distance_is_measured_to_its_edge(client, origin):
    # Centre 200 m away: a 60 m circle reaches to 140 m (found), a 40 m circle only to 160 m (not found).
    near_edge = create(client, shifted(origin, north_m=200), shape={"type": "circle", "radius": 60})
    create(client, shifted(origin, north_m=200, east_m=1), shape={"type": "circle", "radius": 40})
    results = search(client, origin)
    assert ids(results) == [near_edge["id"]]
    assert results[0]["distance_m"] == 140


def test_line_distance_is_measured_to_the_closest_segment(client, origin):
    # A line 100 m east running north-south; its pin and both ends are 500 m+ away, its middle is not.
    start, end = shifted(origin, north_m=-500, east_m=100), shifted(origin, north_m=500, east_m=100)
    line = create(client, start, shape={"type": "line", "points": [list(start), list(end)]})
    results = search(client, origin)
    assert ids(results) == [line["id"]]
    assert results[0]["distance_m"] == 100


def test_custom_radius_is_respected(client, origin):
    report = create(client, shifted(origin, north_m=300))
    assert search(client, origin) == []
    assert ids(search(client, origin, radius=320)) == [report["id"]]


# --- Equivalence classes: status and category. ---

@pytest.mark.parametrize("status, found", [
    ("New", True), ("Under Review", True), ("In Progress", True), ("Resolved", False),
])
def test_only_open_reports_are_suggested(client, origin, status, found):
    report = create(client, shifted(origin, north_m=20))
    if status != "New":
        response = client.patch(f"/api/issues/{report['id']}/status", json={"status": status},
                                headers=admin_headers(client))
        assert response.status_code == 200
    assert (report["id"] in ids(search(client, origin))) is found


def test_other_category_with_unrelated_text_is_not_suggested(client, origin):
    create(client, shifted(origin, north_m=20), title="Не горит фонарь", category="Lighting",
           description="Вечером на улице темно")
    assert search(client, origin, title="Яма на дороге", description="Глубокая яма") == []


def test_same_problem_filed_under_another_category_is_suggested(client, origin):
    sidewalk = create(client, shifted(origin, north_m=20), title="Яма на тротуаре у подъезда", category="Sidewalk",
                      description="Большая яма возле подъезда")
    results = search(client, origin, category="Road", title="Большая яма возле подъезда на тротуаре")
    assert ids(results) == [sidewalk["id"]]
    assert results[0]["same_category"] is False


def test_shared_place_words_alone_do_not_make_reports_similar(client, origin):
    # "у подъезда" makes these texts look alike to character n-grams, but they are different problems.
    create(client, shifted(origin, north_m=20), title="Мусор у подъезда", category="Waste",
           description="Мусор у подъезда")
    assert search(client, origin, category="Road", title="Яма у подъезда", description="Яма у подъезда") == []


# --- Ranking and limits ---

def test_closer_report_ranks_first_when_texts_are_equal(client, origin):
    far = create(client, shifted(origin, north_m=120))
    near = create(client, shifted(origin, north_m=30))
    assert ids(search(client, origin)) == [near["id"], far["id"]]


def test_similar_text_can_outrank_a_slightly_closer_report(client, origin):
    unrelated = create(client, shifted(origin, north_m=30), title="Стёрлась разметка",
                       description="Не видно разметки полос")
    matching = create(client, shifted(origin, north_m=60), title="Глубокая яма на дороге",
                      description="Глубокая яма посреди дороги")
    results = search(client, origin, title="Глубокая яма на дороге", description="Яма посреди дороги")
    assert ids(results) == [matching["id"], unrelated["id"]]
    assert results[0]["text_similarity"] > results[1]["text_similarity"]


def test_at_most_five_reports_are_returned(client, origin):
    for metres in range(10, 80, 10):
        create(client, shifted(origin, north_m=metres))
    results = search(client, origin)
    assert len(results) == 5
    assert [item["distance_m"] for item in results] == [10, 20, 30, 40, 50]


def test_reports_this_browser_already_confirmed_are_marked(client, origin):
    report = create(client, shifted(origin, north_m=20))
    voter = "similar-voter-0000001"
    client.put(f"/api/issues/{report['id']}/confirmations/seen", json={"voter_id": voter})
    assert search(client, origin, voter_id=voter)[0]["user_seen"] is True
    assert search(client, origin)[0]["user_seen"] is False


# --- Validation ---

@pytest.mark.parametrize("override, status", [
    ({"latitude": 91}, 422),
    ({"longitude": -181}, 422),
    ({"radius": 9}, 422),
    ({"radius": 501}, 422),
    ({"title": "x" * 101}, 422),
    ({"voter_id": "short"}, 422),
    ({"voter_id": "has spaces in it, not valid"}, 422),
    ({"category": "Parks"}, 400),
])
def test_invalid_input_is_rejected(client, override, status):
    body = {"latitude": 43.24, "longitude": 76.95, "category": "Road", **override}
    assert client.post("/api/issues/similar", json=body).status_code == status


# --- Without scikit-learn: distance still works, text-based matching switches off. ---

def test_works_without_scikit_learn(client, origin, monkeypatch):
    same = create(client, shifted(origin, north_m=40))
    create(client, shifted(origin, north_m=20), title="Яма на тротуаре у подъезда", category="Sidewalk",
           description="Большая яма возле подъезда")
    monkeypatch.setattr(classifier, "TfidfVectorizer", None)
    results = search(client, origin, title="Большая яма возле подъезда на тротуаре")
    assert ids(results) == [same["id"]]
    assert results[0]["text_similarity"] == 0
