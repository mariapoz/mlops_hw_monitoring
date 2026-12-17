"""Материализация и online-скоринг на момент последнего заказа."""
import os
from datetime import timedelta
from pathlib import Path

import mlflow
import pandas as pd
from feast import FeatureStore

from promote_model import REGISTERED_MODEL_NAME
from schema import FEATURE_COLS, HISTORY_COLS, ORDER_COLS

ROOT = Path(__file__).resolve().parents[1]
REPO = ROOT / "feature_store"
REFS = [f"customer_activity_features:{name}" for name in HISTORY_COLS]


def materialize():
    store = FeatureStore(repo_path=str(REPO))
    times = pd.read_parquet(REPO / "data/customer_features.parquet", columns=["event_timestamp"])
    # Окно привязано к данным, в том числе для исторических дат Olist.
    start = times.event_timestamp.min().to_pydatetime() - timedelta(seconds=1)
    end = times.event_timestamp.max().to_pydatetime() + timedelta(seconds=1)
    store.materialize(start_date=start, end_date=end)
    return store


def online_frame(store, order):
    values = store.get_online_features(
        features=REFS, entity_rows=[{"customer_id": str(order["customer_id"])}]
    ).to_df()
    if values.empty or values[HISTORY_COLS].isna().any().any():
        raise LookupError("В Redis нет полной истории для этого customer_id")
    for col in ORDER_COLS:
        values[col] = order[col]
    return values[FEATURE_COLS].astype("float64")


def load_champion():
    mlflow.set_tracking_uri(os.getenv("MLFLOW_TRACKING_URI", "http://localhost:5000"))
    return mlflow.pyfunc.load_model(f"models:/{REGISTERED_MODEL_NAME}@Champion")


if __name__ == "__main__":
    test = pd.read_parquet(ROOT / "dvc_pipeline/data/test_fraud.parquet")
    latest = test.sort_values("event_timestamp").iloc[-1]
    frame = online_frame(FeatureStore(repo_path=str(REPO)), latest)
    print(f"customer_id={latest.customer_id}, fraud_score={load_champion().predict(frame)[0]:.6f}")
