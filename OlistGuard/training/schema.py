"""Контракт между подготовкой, обучением и онлайн-скорингом."""
ORDER_COLS = [
    "total_items_count", "total_products_price", "total_freight_value",
    "freight_ratio", "total_payment_value", "max_installments",
    "payment_sequential_count", "has_credit_card", "has_voucher",
    "has_boleto", "order_hour", "order_dayofweek",
]
HISTORY_COLS = [
    "prior_orders_last_7d", "avg_payment_value", "max_installments_hist",
    "credit_card_ratio",
]
FEATURE_COLS = ORDER_COLS + HISTORY_COLS
