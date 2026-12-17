import json
import logging
import socket
import time

import psycopg
import redis
from psycopg.types.json import Jsonb
from pydantic import ValidationError

from app.domain import Refund, score
from app.storage import GROUP, STREAM, broker, connect, initialize

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
CONSUMER = socket.gethostname()


def process(db, message_id, message):
    try:
        job = json.loads(message["payload"])
        item = Refund.model_validate(job["data"])
        result = score(item)
        with db.transaction():
            db.execute("""
                INSERT INTO decisions
                    (id, created_at, features, amount, score, review, factors, version, source, label)
                VALUES (%s, to_timestamp(%s), %s, %s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (id) DO NOTHING
            """, (job["id"], job["created"], Jsonb(job["data"]), item.amount, result["score"],
                  result["review"], Jsonb(result["factors"]), result["version"], job["source"], job["label"]))
        logging.info("scored id=%s review=%s version=%s", job["id"], result["review"], result["version"])
    except (ValidationError, KeyError, TypeError, ValueError, psycopg.DataError, psycopg.IntegrityError):
        logging.exception("Invalid event %s", message_id)
        broker.xadd("refunds:invalid", {"event": json.dumps(message)}, maxlen=1000)
    with broker.pipeline() as pipe:
        pipe.xack(STREAM, GROUP, message_id)
        pipe.xdel(STREAM, message_id)
        pipe.execute()


def run():
    while True:
        try:
            initialize()
            with connect() as db:
                db.autocommit = True
                cursor = "0-0"
                while True:
                    broker.set("worker:alive", "1", ex=20)
                    # Возвращаем задания, оставшиеся без ACK после сбоя процесса.
                    cursor, abandoned, *_ = broker.xautoclaim(STREAM, GROUP, CONSUMER, 30000, cursor, count=20)
                    for key, message in abandoned:
                        process(db, key, message)
                    for _, messages in broker.xreadgroup(GROUP, CONSUMER, {STREAM: ">"}, count=32, block=1000):
                        for key, message in messages:
                            process(db, key, message)
        except (redis.RedisError, psycopg.Error):
            logging.exception("Storage unavailable, retrying")
            time.sleep(2)


if __name__ == "__main__":
    run()
