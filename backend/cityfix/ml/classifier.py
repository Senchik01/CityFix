"""Text classifiers that suggest a report category and flag likely urgent reports.

Both models are trained in memory from dataset.csv when first needed. No pickled model
files are stored: the dataset is reviewable text, and training takes well under a second.
If scikit-learn is not installed, the app keeps working without suggestions.
"""
import csv
from functools import lru_cache
from pathlib import Path
import re

DATASET = Path(__file__).with_name("dataset.csv")
MIN_TEXT_LENGTH = 3
URGENT_THRESHOLD = 0.5

# Hazard words in Russian, Kazakh and English. A missed dangerous report costs more than a
# false alarm, so any of these flags a report as urgent even when the model is unsure.
DANGER_PATTERNS = [
    r"опасн", r"\bдет(?:и|ей|ям|ьми)\b", r"ребён", r"провод", r"искр", r"оголён", r"оголен", r"люк",
    r"колод(?:ец|ца)\b", r"провал", r"обрушил", r"обвал", r"\bупа(?:л|ла|ло|сть|дёт)\b", r"пожар",
    r"(?<!не )\bгор(?:ит|ят)\b", r"\bдым", r"\bгаз(?:а)?\b", r"затопил", r"гололёд", r"гололед", r"авари", r"\bдтп\b",
    r"шприц", r"стекл", r"светофор", r"арматур",
    r"\bdanger", r"\bkids?\b", r"\bchild", r"\bwires?\b", r"spark", r"exposed", r"manhole", r"sinkhole",
    r"collaps", r"\bfall", r"\bfell\b", r"\bfire\b", r"smoke", r"\bgas\b", r"flood", r"\bicy\b",
    r"accident", r"crash", r"syringe", r"glass", r"traffic (?:light|signal)", r"rebar",
    r"қауіп", r"\bбала(?:лар|ларға)?\b(?!\s+алаң)", r"\bсым", r"ұшқын", r"құдық", r"ойық", r"құла", r"өрт",
    r"жанып жатыр", r"түтін", r"су бас", r"тайғақ", r"апат", r"шыны", r"бағдаршам",
]
DANGER_REGEX = re.compile("|".join(DANGER_PATTERNS), re.IGNORECASE)
# The same patterns widened to whole words, so explanations show "провода" rather than "провод".
DANGER_WORDS_REGEX = re.compile(r"\w*(?:" + "|".join(DANGER_PATTERNS) + r")\w*", re.IGNORECASE)

try:
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.linear_model import LogisticRegression
    from sklearn.pipeline import Pipeline
except ImportError:  # pragma: no cover - exercised only without the optional dependency
    TfidfVectorizer = None


def available():
    return TfidfVectorizer is not None


def normalize(text):
    return " ".join((text or "").split())


def load_dataset(path=DATASET):
    with open(path, encoding="utf-8", newline="") as file:
        rows = list(csv.DictReader(file))
    texts = [row["text"] for row in rows]
    categories = [row["category"] for row in rows]
    urgent = [int(row["urgent"]) for row in rows]
    return texts, categories, urgent


def build_pipeline():
    # Character n-grams inside word boundaries cope with typos and with Russian/Kazakh word
    # endings ("фонарь", "фонаря", "фанарь"); cross-validation scored them above word features.
    features = TfidfVectorizer(lowercase=True, analyzer="char_wb", ngram_range=(2, 5), sublinear_tf=True)
    model = LogisticRegression(C=10, class_weight="balanced", max_iter=5000)
    return Pipeline([("features", features), ("model", model)])


def train(texts, labels):
    return build_pipeline().fit(texts, labels)


@lru_cache(maxsize=1)
def models():
    texts, categories, urgent = load_dataset()
    return train(texts, categories), train(texts, urgent)


def danger_words(text):
    return list(dict.fromkeys(match.group(0).lower() for match in DANGER_WORDS_REGEX.finditer(text)))


def is_urgent(model_probability, text):
    return model_probability >= URGENT_THRESHOLD or bool(DANGER_REGEX.search(text))


def probability(pipeline, text, label):
    return pipeline.predict_proba([text])[0][list(pipeline.classes_).index(label)]


def keywords(pipeline, text, label, limit=3):
    """Words whose removal lowers the model's confidence in `label` the most (occlusion)."""
    words = text.split()
    if len(words) < 2:
        return [word.strip(".,!?:;").lower() for word in words]
    base = probability(pipeline, text, label)
    variants = [" ".join(words[:index] + words[index + 1:]) for index in range(len(words))]
    column = list(pipeline.classes_).index(label)
    drops = base - pipeline.predict_proba(variants)[:, column]
    ranked = sorted(zip(drops, words), reverse=True)
    result = []
    for drop, word in ranked:
        word = word.strip(".,!?:;").lower()
        if drop > 0.01 and len(word) > 1 and word not in result:
            result.append(word)
        if len(result) == limit:
            break
    return result


def suggest(text):
    """Return a category suggestion and an urgency flag for the report text, or None."""
    text = normalize(text)
    if not available() or len(text) < MIN_TEXT_LENGTH:
        return None
    category_model, urgency_model = models()
    probabilities = category_model.predict_proba([text])[0]
    ranked = sorted(zip(category_model.classes_, probabilities), key=lambda item: item[1], reverse=True)
    best, confidence = ranked[0]
    urgency_probability = float(probability(urgency_model, text, 1))
    urgent = is_urgent(urgency_probability, text)
    hazard_words = danger_words(text)
    return {
        "category": {
            "label": str(best),
            "confidence": round(float(confidence), 3),
            "alternatives": [{"label": str(label), "confidence": round(float(value), 3)} for label, value in ranked[1:3]],
            "keywords": keywords(category_model, text, best),
        },
        "urgency": {
            "urgent": urgent,
            "confidence": round(urgency_probability, 3),
            "keywords": (hazard_words or keywords(urgency_model, text, 1))[:3] if urgent else [],
            "source": "rules" if hazard_words and urgency_probability < URGENT_THRESHOLD
            else "model" if urgent and not hazard_words else "model+rules" if urgent else None,
        },
    }
