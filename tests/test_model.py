import json
import random

import pytest
from pydantic import ValidationError

from app.domain import ROOT, Refund, sample, score


def test_new_data_and_holdout_metrics():
    stats = json.loads((ROOT / "model/metrics.json").read_text())
    rng = random.Random(stats["seed"])
    for _ in range(stats["train"] + stats["validation"]):
        sample(rng)
    flagged = hits = positives = 0
    for _ in range(stats["test"]):
        item, label = sample(rng)
        result = score(item)
        assert 0 < result["score"] < 1
        positives += label
        flagged += result["review"]
        hits += label * result["review"]
    assert (flagged, hits, positives) == (stats["flagged"], stats["hits"], stats["positives"])


def test_risk_and_validation():
    base = dict(amount=2300, orders=18, returns=1, age=310, delay=14, accounts=1, changed=False)
    assert not score(Refund(**base))["review"]
    high = Refund(**{**base, "amount": 24000, "accounts": 5, "changed": True, "age": 10})
    assert score(high)["review"]
    with pytest.raises(ValidationError):
        Refund(**{**base, "returns": 19})
