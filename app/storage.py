"""Общий контракт очереди. Решение сохраняется до подтверждения сообщения."""
import json
import os
import random
import time
from uuid import uuid4

import psycopg
import redis
from psycopg.rows import dict_row

from app.domain import ROOT, sample

DATABASE = os.getenv("DATABASE_URL", "postgresql://recheck:demo@localhost:5432/recheck")
broker = redis.Redis.from_url(os.getenv("REDIS_URL", "redis://localhost:6379"),
                              decode_responses=True, socket_timeout=5, socket_connect_timeout=3)
STREAM = "refunds:v1"
GROUP = "risk-workers"


def connect():
    return psycopg.connect(DATABASE, row_factory=dict_row, connect_timeout=5)


def enqueue(item, source="manual", label=None, key=None, created=None):
    key = key or str(uuid4())
    payload = {"id": key, "data": item.model_dump(), "source": source, "label": label,
               "created": created or time.time()}
    broker.xadd(STREAM, {"payload": json.dumps(payload)})
    return key


def simulate(count, seed=None):
    rng = random.Random(seed)
    ids = []
    for i in range(count):
        item, label = sample(rng)
        # Первичный набор имитирует сутки истории. Ручные заявки всегда без метки.
        ts = time.time() - (count-i)*720 if seed is not None else time.time()
        key = f"seed-{i:04d}" if seed is not None else None
        ids.append(enqueue(item, "demo", label, key, ts))
    return ids


def initialize():
    with connect() as db:
        db.execute("SELECT pg_advisory_xact_lock(73201)")
        db.execute((ROOT / "app/schema.sql").read_text())
        try:
            broker.xgroup_create(STREAM, GROUP, id="0", mkstream=True)
        except redis.ResponseError as exc:
            if "BUSYGROUP" not in str(exc):
                raise
        if not db.execute("SELECT 1 FROM app_state WHERE key='seeded'").fetchone():
            simulate(120, seed=56)
            db.execute("INSERT INTO app_state VALUES ('seeded')")
