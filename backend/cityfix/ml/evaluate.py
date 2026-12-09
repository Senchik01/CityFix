"""Measure how well the category and urgency models generalize.

Run from backend/:  python -m cityfix.ml.evaluate
"""
from sklearn.metrics import classification_report, confusion_matrix, f1_score, precision_score, recall_score
from sklearn.model_selection import StratifiedKFold, cross_val_score, train_test_split

from .classifier import DANGER_REGEX, URGENT_THRESHOLD, build_pipeline, is_urgent, load_dataset, train

TEST_SIZE = 0.25
SEED = 42


def holdout_split(texts, labels):
    return train_test_split(texts, labels, test_size=TEST_SIZE, random_state=SEED, stratify=labels)


def category_holdout():
    texts, categories, _ = load_dataset()
    train_texts, test_texts, train_labels, test_labels = holdout_split(texts, categories)
    model = train(train_texts, train_labels)
    return model, test_texts, test_labels, model.predict(test_texts)


def urgency_holdout():
    """Hold-out predictions of the model alone, the hazard-word rules alone, and both combined."""
    texts, _, urgent = load_dataset()
    train_texts, test_texts, train_labels, test_labels = holdout_split(texts, urgent)
    model = train(train_texts, train_labels)
    column = list(model.classes_).index(1)
    probabilities = model.predict_proba(test_texts)[:, column]
    model_only = [int(p >= URGENT_THRESHOLD) for p in probabilities]
    rules_only = [int(bool(DANGER_REGEX.search(text))) for text in test_texts]
    # The same decision function the app uses, so the quality gate tests production logic.
    hybrid = [int(is_urgent(p, text)) for p, text in zip(probabilities, test_texts)]
    return test_texts, test_labels, {"model": model_only, "rules": rules_only, "hybrid": hybrid}


def main():
    texts, categories, urgent = load_dataset()
    folds = StratifiedKFold(n_splits=5, shuffle=True, random_state=SEED)
    print(f"Dataset: {len(texts)} texts, {sum(urgent)} urgent")

    model, test_texts, test_labels, predicted = category_holdout()
    print(f"\n=== Category: hold-out {int(TEST_SIZE * 100)}% ({len(test_texts)} texts) ===")
    print(classification_report(test_labels, predicted, digits=3, zero_division=0))
    print("Confusion matrix (rows = true, columns = predicted):", [str(c) for c in model.classes_])
    print(confusion_matrix(test_labels, predicted, labels=model.classes_))
    scores = cross_val_score(build_pipeline(), texts, categories, cv=folds)
    print(f"5-fold cross-validation accuracy: {scores.mean():.3f} ± {scores.std():.3f}")
    for text, true, guess in zip(test_texts, test_labels, predicted):
        if true != guess:
            print(f"  miss [{true} -> {guess}] {text}")

    test_texts, test_labels, variants = urgency_holdout()
    print(f"\n=== Urgency: hold-out {int(TEST_SIZE * 100)}% ({len(test_texts)} texts, {sum(test_labels)} urgent) ===")
    print("Note: the hazard-word list was written while looking at the whole dataset, so its scores are optimistic.")
    for name, predicted in variants.items():
        print(f"  {name:<7} precision {precision_score(test_labels, predicted, zero_division=0):.3f}"
              f"  recall {recall_score(test_labels, predicted, zero_division=0):.3f}"
              f"  F1 {f1_score(test_labels, predicted, zero_division=0):.3f}")
    for text, true, guess in zip(test_texts, test_labels, variants["hybrid"]):
        if true != guess:
            print(f"  hybrid miss [{true} -> {guess}] {text}")


if __name__ == "__main__":
    main()
