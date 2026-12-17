"""Проверка работающего приложения и пакетный замер от POST до чтения из БД."""
import argparse
import json
import statistics
import time
import urllib.error
import urllib.request


def request(path, data=None, method=None):
    raw = None if data is None else json.dumps(data).encode()
    req = urllib.request.Request(base + path, data=raw, method=method, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=15) as response:
        return json.load(response)


def wait(key):
    for _ in range(150):
        try:
            return request("/api/refunds/" + key)
        except urllib.error.HTTPError as error:
            if error.code != 404:
                raise
            time.sleep(0.02)
    raise RuntimeError("Обработчик не вернул результат")


def check():
    assert request("/health")["worker"]
    example = dict(amount=21990, orders=8, returns=5, age=14, delay=1, accounts=5, changed=True)
    job = request("/api/refunds", example)
    row = wait(job["id"])
    assert row["review"] and row["label"] is None
    reviewed = request("/api/refunds/" + job["id"] + "/verdict", {"fraud": True}, "PUT")
    assert reviewed["label"] == 1
    assert request("/api/dashboard?scope=manual&route=review")["stats"]["hit"] >= 1
    try:
        request("/api/refunds", {**example, "orders": 0})
    except urllib.error.HTTPError as error:
        assert error.code == 422
    else:
        raise AssertionError("Проверка количества возвратов не сработала")
    print("API, очередь, БД, фильтр, валидация и вердикт проверены")


def benchmark():
    rates = []
    for _ in range(5):
        start = time.perf_counter()
        keys = request("/api/simulate?count=100", {}, "POST")["ids"]
        assert len(set(keys)) == 100
        for key in keys:
            assert wait(key)["source"] == "demo"
        elapsed = time.perf_counter() - start
        rates.append(len(keys) / elapsed)
    print(json.dumps({"batches": 5, "batch_size": 100, "requests_per_sec": rates,
                      "median_per_sec": statistics.median(rates)}, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default="http://127.0.0.1:8080")
    parser.add_argument("--benchmark", action="store_true")
    args = parser.parse_args()
    base = args.url.rstrip("/")
    benchmark() if args.benchmark else check()
