"""Обучение на независимой демонстрационной выборке и экспорт в JSON."""
import json
import random

import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, precision_recall_curve, precision_score, recall_score
from sklearn.preprocessing import StandardScaler

from app.domain import NAMES, ROOT, sample, score, vector


def main():
    rng = random.Random(731)
    rows = [sample(rng) for _ in range(20000)]
    x = np.asarray([vector(item) for item, _ in rows])
    y = np.asarray([target for _, target in rows])
    scaler = StandardScaler().fit(x[:12000])
    inputs = scaler.transform(x)
    clf = LogisticRegression(max_iter=500).fit(inputs[:12000], y[:12000])
    val = clf.predict_proba(inputs[12000:16000])[:, 1]
    precision, recall, thresholds = precision_recall_curve(y[12000:16000], val)
    f1 = 2 * precision * recall / np.maximum(precision + recall, 1e-12)
    threshold = float(thresholds[np.argmax(f1[:-1])])
    model = dict(version="lr-1", features=NAMES, mean=scaler.mean_.tolist(),
                 scale=scaler.scale_.tolist(), coef=clf.coef_[0].tolist(),
                 intercept=float(clf.intercept_[0]), threshold=threshold)
    test = y[16000:]
    p = clf.predict_proba(inputs[16000:])[:, 1]
    np.testing.assert_allclose(p, [score(r, model)["score"] for r, _ in rows[16000:]], atol=1e-12)
    alert = p >= threshold
    results = dict(seed=731, train=12000, validation=4000, test=len(test), positives=int(test.sum()),
                   threshold=threshold, flagged=int(alert.sum()), hits=int(test[alert].sum()),
                   average_precision=float(average_precision_score(test, p)),
                   baseline_ap=float(test.mean()), precision=float(precision_score(test, alert)),
                   recall=float(recall_score(test, alert)))
    for name, data in [("risk", model), ("metrics", results)]:
        (ROOT / f"model/{name}.json").write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n")
    print(results)


if __name__ == "__main__":
    main()
