"""HTTP-интерфейс оператора, интеграции и мониторинга."""
import logging
import os
from contextlib import asynccontextmanager
from typing import Literal

import psycopg
import redis
from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from app.domain import MODEL, ROOT, Refund
from app.storage import STREAM, broker, connect, enqueue, initialize, simulate

log = logging.getLogger("uvicorn.error")


@asynccontextmanager
async def startup(app):
    initialize()
    yield


app = FastAPI(title="Recheck · Контроль возвратов", version="1.0", lifespan=startup)
app.mount("/ui", StaticFiles(directory=ROOT / "ui"), name="ui")


@app.get("/", include_in_schema=False)
def home():
    return FileResponse(ROOT / "ui/index.html")


@app.get("/health")
def health():
    try:
        with connect() as db:
            db.execute("SELECT 1")
        if not broker.exists("worker:alive"):
            raise HTTPException(503, "Ожидаем обработчик")
        return {"worker": True, "pending": broker.xlen(STREAM), "model": MODEL["version"],
                "threshold": MODEL["threshold"], "grafana_port": int(os.getenv("GRAFANA_PORT", 3000))}
    except (redis.RedisError, psycopg.Error) as exc:
        raise HTTPException(503, "Хранилище недоступно") from exc


@app.post("/api/refunds", status_code=202, summary="Отправить возврат на скоринг")
def submit(item: Refund):
    try:
        key = enqueue(item)
    except redis.RedisError as exc:
        raise HTTPException(503, "Очередь недоступна") from exc
    log.info("accepted id=%s", key)
    return {"id": key, "status": "queued"}


@app.post("/api/simulate", status_code=202, summary="Добавить синтетические заявки с известным исходом")
def simulation(count: int = Query(12, ge=1, le=100)):
    return {"ids": simulate(count)}


@app.get("/api/refunds/{key}", summary="Результат по идентификатору")
def get_decision(key: str):
    with connect() as db:
        row = db.execute("SELECT * FROM decisions WHERE id=%s", (key,)).fetchone()
    if not row:
        raise HTTPException(404, "Результат ещё не найден")
    return row


class Verdict(BaseModel):
    fraud: bool


@app.put("/api/refunds/{key}/verdict", summary="Сохранить итог ручной проверки")
def verdict(key: str, decision: Verdict):
    with connect() as db:
        row = db.execute("""UPDATE decisions SET label=%s, reviewed_at=now()
                            WHERE id=%s AND source='manual' RETURNING *""",
                         (int(decision.fraud), key)).fetchone()
    if not row:
        raise HTTPException(404, "Нужна заявка оператора")
    log.info("verdict id=%s fraud=%s", key, decision.fraud)
    return row


@app.get("/api/dashboard", summary="История, воронка и распределение риска по фильтрам")
def dashboard(period: Literal["24h", "7d", "all"] = "24h",
              scope: Literal["all", "manual", "demo"] = "all",
              route: Literal["all", "review", "pass", "open"] = "all",
              page: int = Query(1, ge=1, le=100000)):
    clauses, params = ["TRUE"], []
    if period != "all":
        clauses.append("created_at >= now() - %s::interval")
        params.append("24 hours" if period == "24h" else "7 days")
    if scope != "all":
        clauses.append("source=%s")
        params.append(scope)
    if route != "all":
        clauses.append({"review": "review", "pass": "NOT review", "open": "label IS NULL"}[route])
    where = " WHERE " + " AND ".join(clauses)
    with connect() as db:
        db.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ")
        stats = db.execute("""
          SELECT count(*) AS total, count(*) FILTER(WHERE review) AS flagged,
                 coalesce(sum(amount) FILTER(WHERE review),0) AS exposure,
                 count(*) FILTER(WHERE review AND label=1) AS hit,
                 count(*) FILTER(WHERE review AND label IS NOT NULL) AS checked,
                 count(*) FILTER(WHERE label IS NULL) AS pending
          FROM decisions""" + where, params).fetchone()
        bins = db.execute("""SELECT least(9,floor(score*10)::int) AS bucket, count(*) AS n,
                                    count(*) FILTER(WHERE review) AS flagged
                             FROM decisions""" + where + " GROUP BY 1 ORDER BY 1", params).fetchall()
        rows = db.execute("SELECT * FROM decisions" + where +
                          " ORDER BY created_at DESC, id LIMIT 10 OFFSET %s", [*params, (page-1)*10]).fetchall()
    return {"stats": stats, "bins": bins, "rows": rows, "threshold": MODEL["threshold"]}
