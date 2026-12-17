"""Оптимизация CatBoost с вложенными запусками MLflow и упаковкой Custom PyFunc."""
import argparse
import os
import tempfile
from pathlib import Path

import mlflow
import numpy as np
import optuna
import pandas as pd
from catboost import CatBoostClassifier
from mlflow.models import infer_signature
from sklearn.metrics import average_precision_score
from sklearn.model_selection import StratifiedKFold

from pyfunc_model import FraudPyFuncModel
from schema import FEATURE_COLS

ROOT = Path(__file__).resolve().parents[1]
MLFLOW_TRACKING_URI = os.getenv("MLFLOW_TRACKING_URI", "http://localhost:5000")
EXPERIMENT_NAME = "olistguard_fraud_hpo"
SEED = 42


def load_data():
    path = ROOT / "dvc_pipeline/data/train_fraud.parquet"
    if not path.exists():
        raise FileNotFoundError("Подготовьте данные командой uv run dvc repro dvc_pipeline/dvc.yaml")
    return pd.read_parquet(path)


def fit_model(x, y, params, iterations):
    # Вес положительного класса рассчитываем только по обучающей части фолда.
    model = CatBoostClassifier(
        **params, iterations=iterations, random_seed=SEED, thread_count=2,
        scale_pos_weight=float((y == 0).sum() / (y == 1).sum()),
        verbose=False, allow_writing_files=False,
    )
    model.fit(x, y)
    return model


def log_pyfunc(model, features):
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "fraud.cbm"
        model.save_model(str(path))
        example = features.iloc[:3].copy()
        mlflow.pyfunc.log_model(
            name="model",
            python_model=FraudPyFuncModel(),
            artifacts={"catboost_model": str(path)},
            code_paths=[str(Path(__file__).with_name("pyfunc_model.py"))],
            signature=infer_signature(example, model.predict_proba(example)[:, 1]),
            input_example=example,
            pip_requirements=[
                f"{pkg}=={__import__(pkg).__version__}"
                for pkg in ("mlflow", "catboost", "pandas", "numpy", "cloudpickle")
            ],
        )


def run_hpo_study(n_trials: int = 5):
    if n_trials < 1:
        raise ValueError("Нужен хотя бы один trial")
    mlflow.set_tracking_uri(MLFLOW_TRACKING_URI)
    mlflow.set_experiment(EXPERIMENT_NAME)
    df = load_data()
    x = df[FEATURE_COLS].astype("float64")
    y = df["is_fraud"]
    if set(y.unique()) != {0, 1} or y.value_counts().min() < 3:
        raise ValueError("Для трёх фолдов нужно минимум три примера каждого класса")
    iterations = 15 if os.getenv("HPO_FAST") == "1" else 300
    splitter = StratifiedKFold(n_splits=3, shuffle=True, random_state=SEED)
    folds = list(splitter.split(x, y))

    with mlflow.start_run(run_name="optuna_study_master") as parent:
        mlflow.log_params({
            "n_trials": n_trials, "iterations": iterations, "seed": SEED,
            "n_splits": len(folds), "train_rows": len(x),
            "scale_pos_weight": float((y == 0).sum() / (y == 1).sum()),
        })
        if "source" in df:
            mlflow.set_tag("dataset_source", str(df["source"].iloc[0]))

        def objective(trial: optuna.Trial) -> float:
            params = {
                "depth": trial.suggest_int("depth", 4, 8),
                "learning_rate": trial.suggest_float("learning_rate", 0.01, 0.2, log=True),
                "l2_leaf_reg": trial.suggest_float("l2_leaf_reg", 1.0, 10.0),
            }
            with mlflow.start_run(run_name=f"trial_{trial.number}", nested=True):
                mlflow.log_params(params)
                scores = []
                for i, (train, valid) in enumerate(folds):
                    model = fit_model(x.iloc[train], y.iloc[train], params, iterations)
                    prob = model.predict_proba(x.iloc[valid])[:, 1]
                    score = float(average_precision_score(y.iloc[valid], prob))
                    mlflow.log_metric("fold_pr_auc", score, step=i)
                    scores.append(score)
                mean_pr_auc = float(np.mean(scores))
                mlflow.log_metric("val_pr_auc", mean_pr_auc)
                return mean_pr_auc

        study = optuna.create_study(direction="maximize", sampler=optuna.samplers.TPESampler(seed=SEED))
        study.optimize(objective, n_trials=n_trials)
        mlflow.log_params({f"best_{k}": v for k, v in study.best_params.items()})
        mlflow.log_metric("best_pr_auc", study.best_value)
        model = fit_model(x, y, study.best_params, iterations)
        log_pyfunc(model, x)
        print(f"Лучший trial {study.best_trial.number}, PR-AUC {study.best_value:.5f}")
        print(f"RUN_ID={parent.info.run_id}")
        return parent.info.run_id


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--trials", type=int, default=3)
    run_hpo_study(parser.parse_args().trials)
