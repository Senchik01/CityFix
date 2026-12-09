"""Tests for the category / urgency models and the API built on them.

ML output is probabilistic, so instead of exact answers these tests check:
quality gates on held-out data, fixed regression examples, robustness to noisy input,
and that the app degrades gracefully without the model.
"""
import pytest
from sklearn.metrics import accuracy_score, recall_score

from cityfix.ml import classifier
from cityfix.ml.evaluate import category_holdout, urgency_holdout
from test_api import admin_headers, client  # noqa: F401  (pytest fixture)


# --- Quality gates: fail if a dataset or model change makes the models clearly worse. ---
# Thresholds sit a little below the measured values (category ≈ 0.79, hybrid urgency recall ≈ 0.90)
# so that normal small changes pass but a real regression does not.

def test_category_accuracy_on_holdout_meets_gate():
    _, _, expected, predicted = category_holdout()
    assert accuracy_score(expected, predicted) >= 0.75


def test_hybrid_urgency_recall_on_holdout_meets_gate():
    _, expected, variants = urgency_holdout()
    assert recall_score(expected, variants["hybrid"]) >= 0.80


def test_hybrid_urgency_finds_more_urgent_reports_than_model_alone():
    _, expected, variants = urgency_holdout()
    assert recall_score(expected, variants["hybrid"]) > recall_score(expected, variants["model"])


# --- Regression examples: clear cases in all three languages must keep working. ---

@pytest.mark.parametrize("text, category", [
    ("Не горит фонарь у остановки, вечером темно", "Lighting"),
    ("Большая яма на дороге возле перекрёстка", "Road"),
    ("Мусор не вывозят уже неделю", "Waste"),
    ("Скамейка в парке сломана", "Other"),
    ("Streetlight is out on my street", "Lighting"),
    ("Deep pothole on the main road", "Road"),
    ("Overflowing garbage bins in the yard", "Waste"),
    ("Тротуардағы плиткалар сынған", "Sidewalk"),
    ("Көше шамы жанбайды", "Lighting"),
    ("Қоқыс шығарылмайды", "Waste"),
])
def test_clear_examples_get_expected_category(text, category):
    assert classifier.suggest(text)["category"]["label"] == category


@pytest.mark.parametrize("text", [
    "Оборваны провода, рядом играют дети",
    "Открытый люк на тротуаре",
    "Garbage is on fire next to the school",
    "Не работает светофор на перекрёстке",
    "Тротуарда мұз, адамдар құлап жатыр",
])
def test_dangerous_reports_are_urgent(text):
    urgency = classifier.suggest(text)["urgency"]
    assert urgency["urgent"]
    assert urgency["keywords"]


@pytest.mark.parametrize("text", [
    "не работает светофор",
    "Горит мусор в контейнере",
])
def test_hazard_words_catch_what_the_model_misses(text):
    # The model alone scores these texts well below the threshold; only the hazard words save them.
    _, urgency_model = classifier.models()
    assert classifier.probability(urgency_model, text, 1) < classifier.URGENT_THRESHOLD
    urgency = classifier.suggest(text)["urgency"]
    assert urgency["urgent"]
    assert urgency["source"] == "rules"


@pytest.mark.parametrize("text", [
    "Не горит фонарь у остановки",  # "горит" alone would mean fire; the negation must not
    "Фонари не горят во дворе",
    "Граффити на стене дома",
    "Жаңа ауданда балалар алаңы жоқ",  # "балалар алаңы" is a playground, not a child in danger
])
def test_ordinary_reports_are_not_urgent(text):
    assert not classifier.suggest(text)["urgency"]["urgent"]


# --- Robustness: noise in the input should not change the answer. ---

@pytest.mark.parametrize("noisy, clean", [
    ("ФОНАРЬ НЕ ГОРИТ", "фонарь не горит"),
    ("   фонарь    не горит  ", "фонарь не горит"),
    ("фанарь не гарит", "фонарь не горит"),  # typos
])
def test_noise_does_not_change_category(noisy, clean):
    assert classifier.suggest(noisy)["category"]["label"] == classifier.suggest(clean)["category"]["label"]


def test_same_input_gives_same_output():
    assert classifier.suggest("Яма на дороге") == classifier.suggest("Яма на дороге")


@pytest.mark.parametrize("text", ["", "  ", "ab", None])
def test_too_short_text_gives_no_suggestion(text):
    assert classifier.suggest(text) is None


def test_confidences_are_valid_probabilities():
    category = classifier.suggest("Яма на дороге")["category"]
    values = [category["confidence"], *(item["confidence"] for item in category["alternatives"])]
    assert all(0 <= value <= 1 for value in values)
    assert values == sorted(values, reverse=True)


# --- API ---

def test_suggest_endpoint_returns_suggestion(client):
    response = client.post("/api/ml/suggest", json={"title": "Не горит фонарь", "description": "Темно у подъезда"})
    assert response.status_code == 200
    body = response.json()
    assert body["available"] is True
    assert body["suggestion"]["category"]["label"] == "Lighting"


def test_suggest_endpoint_handles_empty_and_too_long_input(client):
    assert client.post("/api/ml/suggest", json={}).json()["suggestion"] is None
    assert client.post("/api/ml/suggest", json={"title": "x" * 101}).status_code == 422


def create(client, title, description):
    response = client.post("/api/issues", data={
        "title": title, "description": description, "category": "Other", "latitude": "10", "longitude": "10",
    })
    assert response.status_code == 201, response.text
    return response.json()


def test_urgent_report_is_flagged_and_raised_in_queue(client):
    calm = create(client, "Граффити на стене", "Нарисовали на стене дома")
    urgent = create(client, "Оборваны провода", "Провода висят до земли, рядом ходят дети")
    assert urgent["urgent"] is True and urgent["urgency_source"]
    assert calm["urgent"] is False

    queue = client.get("/api/admin/review-queue", headers=admin_headers(client)).json()
    ids = [item["id"] for item in queue]
    assert ids.index(urgent["id"]) < ids.index(calm["id"])
    by_id = {item["id"]: item for item in queue}
    assert by_id[urgent["id"]]["priority_score"] - by_id[calm["id"]]["priority_score"] == 10


def test_admin_can_override_urgency(client):
    issue = create(client, "Граффити на стене", "Нарисовали на стене дома")
    url = f"/api/issues/{issue['id']}/urgency"
    assert client.patch(url, json={"urgent": True}).status_code == 401

    response = client.patch(url, json={"urgent": True}, headers=admin_headers(client))
    assert response.status_code == 200
    assert response.json()["urgent"] is True
    assert response.json()["urgency_source"] == "admin"
    assert client.patch("/api/issues/999999/urgency", json={"urgent": True},
                        headers=admin_headers(client)).status_code == 404


def test_app_works_without_scikit_learn(client, monkeypatch):
    monkeypatch.setattr(classifier, "TfidfVectorizer", None)
    assert client.post("/api/ml/suggest", json={"title": "Яма на дороге"}).json() == {
        "available": False, "suggestion": None,
    }
    issue = create(client, "Оборваны провода", "Провода висят до земли")
    assert issue["urgent"] is False
