"""Регрессии на границе временного окна и при повторной покупке."""
import pandas as pd

from dvc_pipeline.preprocess import add_history, demo_orders
from schema import HISTORY_COLS


def test_history_is_past_only_and_scoped_to_customer():
    data = demo_orders(42).head(4).copy()
    data["customer_id"] = ["A", "B", "A", "A"]
    data["event_timestamp"] = pd.to_datetime(
        ["2017-12-01", "2017-12-03", "2017-12-08", "2017-12-09"], utc=True
    )
    data["total_payment_value"] = [20., 1000., 40., 999.]
    data["max_installments"] = [2, 12, 4, 10]
    data["has_credit_card"] = [1, 0, 0, 1]
    result = add_history(data.iloc[::-1])
    assert result[HISTORY_COLS].values.tolist() == [
        [0, 0, 0, 0], [0, 0, 0, 0], [1, 20, 2, 1], [1, 30, 4, 0.5]
    ]
