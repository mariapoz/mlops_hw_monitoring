"""Подготовить временное разбиение и срезы истории до текущего заказа."""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "training"))
from schema import HISTORY_COLS, ORDER_COLS


def demo_orders(seed):
    rng = np.random.default_rng(seed)
    n = 3000
    ts = pd.date_range("2017-11-01", periods=n, freq="40min", tz="UTC")
    items = rng.integers(1, 6, n)
    price = np.round(items * rng.lognormal(3.8, 0.75, n), 2)
    freight = np.round(rng.uniform(3, 35, n) * items, 2)
    payment = price + freight
    card = rng.binomial(1, 0.7, n)
    voucher = rng.binomial(1, 0.1, n)
    installments = np.where(card, rng.integers(1, 13, n), 1)
    # Управляемая зависимость метки от части признаков для проверки пайплайна.
    risk = -5.2 + 1.8*(payment > 400) + 1.5*(installments >= 9) + 1.2*(ts.hour < 6) + voucher
    return pd.DataFrame({
        "customer_id": [f"cust_{i:04d}" for i in rng.integers(0, 250, n)],
        "event_timestamp": ts, "total_items_count": items, "total_products_price": price,
        "total_freight_value": freight, "freight_ratio": freight / price,
        "total_payment_value": payment, "max_installments": installments,
        "payment_sequential_count": 1 + voucher, "has_credit_card": card,
        "has_voucher": voucher, "has_boleto": 1 - card, "order_hour": ts.hour,
        "order_dayofweek": ts.dayofweek, "is_fraud": rng.binomial(1, 1/(1+np.exp(-risk))),
    })


def add_history(df):
    df = df.copy()
    df["event_timestamp"] = pd.to_datetime(df["event_timestamp"], utc=True, errors="raise")
    required = ["customer_id", "event_timestamp", "is_fraud", *ORDER_COLS]
    if df[required].isna().any().any() or not df["is_fraud"].isin([0, 1]).all():
        raise ValueError("Проверьте пропуски и бинарную метку is_fraud")
    df["customer_id"] = df["customer_id"].astype(str)
    if df.duplicated(["customer_id", "event_timestamp"]).any():
        raise ValueError("Для каждого customer_id нужна уникальная временная метка заказа")
    df = df.sort_values("event_timestamp").reset_index(drop=True)
    by_user = df.groupby("customer_id", sort=False)
    count = by_user.cumcount()
    for feature, source in [("avg_payment_value", "total_payment_value"),
                            ("credit_card_ratio", "has_credit_card")]:
        prior_sum = by_user[source].cumsum() - df[source]
        df[feature] = prior_sum.div(count.where(count > 0)).fillna(0).astype("float32")
    maxima = by_user["max_installments"].cummax()
    df["max_installments_hist"] = maxima.groupby(df["customer_id"]).shift().fillna(0).astype("int64")
    # Закрытая левая граница включает заказ ровно семь дней назад, текущий исключён.
    rolled = by_user.rolling("7D", on="event_timestamp", closed="left", min_periods=0)
    weekly = rolled["total_payment_value"].count().rename("prior_orders_last_7d")
    df = df.join(weekly, on=["customer_id", "event_timestamp"])
    df["prior_orders_last_7d"] = df["prior_orders_last_7d"].astype("int64")
    return df


def main():
    params = yaml.safe_load((HERE / "params.yaml").read_text())
    mode = params["source"]
    if mode == "demo":
        data = demo_orders(params["split"]["random_seed"])
    elif mode == "parquet":
        data = pd.read_parquet(HERE / "source/orders.parquet")
    else:
        raise ValueError("source должен быть demo или parquet")
    orders = add_history(data)
    orders["source"] = mode
    cutoff = pd.Timestamp(params["split"]["test_cutoff_date"], tz="UTC")
    train = orders["event_timestamp"] < cutoff
    if train.all() or not train.any():
        raise ValueError("Выберите test_cutoff_date внутри диапазона дат")
    (HERE / "data").mkdir(exist_ok=True)
    for name, mask in [("train", train), ("test", ~train)]:
        part = orders.loc[mask]
        part.to_parquet(HERE / f"data/{name}_fraud.parquet", index=False)
        print(f"{mode} / {name}: {len(part)} заказов, {part.is_fraud.sum()} положительных")
    snapshots = orders[["customer_id", "event_timestamp", *HISTORY_COLS]].copy()
    snapshots["created_timestamp"] = snapshots["event_timestamp"]
    folder = HERE.parent / "feature_store/data"
    folder.mkdir(exist_ok=True)
    snapshots.to_parquet(folder / "customer_features.parquet", index=False)


if __name__ == "__main__":
    main()
