"""Проверка переносимости PyFunc, сохранённой во время контрольного прогона."""
import json
from pathlib import Path

import mlflow
import numpy as np
from sklearn.metrics import average_precision_score

from dvc_pipeline.preprocess import add_history, demo_orders
from schema import FEATURE_COLS


def test_exported_model_reproduces_control_run():
    example = Path(__file__).resolve().parents[1] / "example"
    report = json.loads((example / "results.json").read_text())
    model = mlflow.pyfunc.load_model(str(example / "model"))
    test = add_history(demo_orders(42)).iloc[report["train_rows"]:]
    scores = model.predict(test[FEATURE_COLS].astype("float64"))
    assert len(scores) == report["test_rows"]
    assert np.all((0 <= scores) & (scores <= 1))
    np.testing.assert_allclose(scores[-1], report["online_score"], rtol=1e-5)
    np.testing.assert_allclose(average_precision_score(test.is_fraud, scores), report["test_pr_auc"])
