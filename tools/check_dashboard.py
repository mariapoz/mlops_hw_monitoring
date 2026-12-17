"""Проверка запросов всех панелей через подключённый источник Grafana."""
import json
import sys
import urllib.request
from pathlib import Path

dashboard = json.loads(Path(sys.argv[1]).read_text())["dashboard"]
assert len(dashboard["panels"]) == 8
for panel in dashboard["panels"]:
    query = dict(panel["targets"][0], intervalMs=60000, maxDataPoints=1000)
    body = {"queries": [query], "from": "now-24h", "to": "now"}
    request = urllib.request.Request(
        "http://127.0.0.1:3000/api/ds/query",
        headers={"Content-Type": "application/json"},
        data=json.dumps(body).encode(),
    )
    with urllib.request.urlopen(request, timeout=15) as response:
        result = json.load(response)["results"]["A"]
    assert result.get("frames") and not result.get("error"), result
    print(panel["title"], "OK")
