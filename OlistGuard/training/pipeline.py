"""Препроцессинг → Feast → HPO → Registry → контрольный прогноз."""
import argparse
import json
import subprocess

import mlflow
import numpy as np
import pandas as pd
from mlflow.tracking import MlflowClient
from sklearn.metrics import average_precision_score, roc_auc_score

from promote_model import REGISTERED_MODEL_NAME, promote_to_champion
from schema import FEATURE_COLS, HISTORY_COLS
from score_online import load_champion, materialize, online_frame
from train_optuna import ROOT, run_hpo_study


def run(trials):
    subprocess.run(["dvc", "repro", "dvc_pipeline/dvc.yaml"], cwd=ROOT, check=True)
    subprocess.run(["feast", "apply"], cwd=ROOT / "feature_store", check=True)
    store = materialize()
    test = pd.read_parquet(ROOT / "dvc_pipeline/data/test_fraud.parquet")
    if set(test.is_fraud.unique()) != {0, 1}:
        raise ValueError("Для оценки ROC-AUC в тестовой выборке нужны оба класса")
    latest = test.iloc[-1]
    frame = online_frame(store, latest)
    np.testing.assert_allclose(frame.iloc[0], latest[FEATURE_COLS].astype(float), rtol=1e-5)
    run_id = run_hpo_study(n_trials=trials)
    client = MlflowClient()
    parent = client.get_run(run_id)
    children = client.search_runs(
        [parent.info.experiment_id], filter_string=f"tags.mlflow.parentRunId = '{run_id}'",
        order_by=["attributes.start_time ASC"],
    )
    if len(children) != trials or any(c.info.status != "FINISHED" for c in children):
        raise RuntimeError("Неполный набор дочерних запусков")
    version = promote_to_champion(run_id)
    champion = client.get_model_version_by_alias(REGISTERED_MODEL_NAME, "Champion")
    if version.version != champion.version:
        raise RuntimeError("Алиас указывает на другую версию")
    model = load_champion()
    online_score = float(model.predict(frame)[0])
    scores = model.predict(test[FEATURE_COLS].astype("float64"))
    np.testing.assert_allclose(online_score, scores[-1], rtol=1e-5)
    metrics = {"test_pr_auc": float(average_precision_score(test.is_fraud, scores)),
               "test_roc_auc": float(roc_auc_score(test.is_fraud, scores)),
               "test_positive_rate": float(test.is_fraud.mean())}
    with mlflow.start_run(run_id=run_id):
        mlflow.log_metrics(metrics)
    report = {
        "source": test.source.iloc[0], "train_rows": int(parent.data.params["train_rows"]),
        "test_rows": len(test), "test_positives": int(test.is_fraud.sum()),
        "run_id": run_id, "model": REGISTERED_MODEL_NAME, "champion_version": version.version,
        "trials": [{"name": c.info.run_name, "params": c.data.params,
                    "val_pr_auc": c.data.metrics["val_pr_auc"],
                    "folds": [m.value for m in client.get_metric_history(c.info.run_id, "fold_pr_auc")]}
                   for c in children],
        "best_pr_auc": parent.data.metrics["best_pr_auc"], **metrics,
        "online_features": frame[HISTORY_COLS].iloc[0].to_dict(), "online_score": online_score,
    }
    output = ROOT / "results.json"
    output.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n")
    print(output.read_text())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--trials", type=int, default=3)
    run(parser.parse_args().trials)
