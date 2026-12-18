import httpx
from fastapi.testclient import TestClient

from kpi_intelligence import api
from kpi_intelligence.db import query
from kpi_intelligence.notifications import claim, deliver, queue
from kpi_intelligence.orchestration import pipeline
from kpi_intelligence.sample import START, sample


def test_flow(db, monkeypatch):
    monkeypatch.setattr(api, "engine", db)
    client = TestClient(api.app)
    p = "/api/v1"

    def post(path, **kw):
        r = client.post(p + path, **kw)
        assert r.status_code == 200, r.text
        return r.json()

    assert (
        post(
            "/sources/1/imports",
            files={"file": ("sample.csv", sample(0))},
            params={"day": str(START), "count": 20, "complete": True},
        )["status"]
        == "succeeded"
    )
    post("/metrics/1/rules", json={"method": "threshold", "upper": 1, "alert_enabled": True})
    assert post("/runs/detection")["events"] == 3
    assert pipeline(db)["events"] == 0
    assert len(client.get(p + "/series/1/observations").json()) == 1
    assert client.get(p + "/anomalies/1").json()["summary"]
    with db.begin() as c:
        assert queue(c, 1)
        assert not queue(c, 1)

    def fail(m):
        raise TimeoutError()

    assert deliver(db, fail) == "failed"
    with db.begin() as c:
        query(c, "update alert_delivery set next_retry_at=now()")
        assert claim(c)
        assert not claim(c)
        query(c, "update alert_delivery set lease_until=now()-interval '1 minute'")
    assert deliver(db) == "sent"
    assert (
        "Synthetic event"
        in httpx.get("http://127.0.0.1:18025/api/v1/messages").json()["messages"][0]["Snippet"]
    )
    assert post("/anomalies/1/reviews", json={"action": "acknowledged"})["action"] == "acknowledged"

    assert post("/anomalies/1/preview")["created"] == 0
    post(
        "/metrics/1/rules",
        json={
            "method": "threshold",
            "upper": 1,
            "medium": 2000,
            "high": 3000,
            "alert_enabled": True,
        },
    )
    post("/runs/detection")
    assert post("/anomalies/4/preview")["created"] == 1
    assert client.get(p + "/deliveries").json()[0]["status"] == "suppressed"


def test_schedule(db, tmp_path):
    import json

    folder = tmp_path / "incoming"
    folder.mkdir()
    (folder / "batch.csv").write_bytes(sample(0))
    (folder / "batch.json").write_text(
        json.dumps({"day": str(START), "count": 20, "complete": True, "format": "csv"})
    )
    with db.begin() as c:
        query(c, "select pg_advisory_xact_lock(40291)")
        assert pipeline(db) == {"busy": True}
    assert pipeline(db) == pipeline(db)
    with db.begin() as c:
        assert len(query(c, "select * from ingestion_run").all()) == 1
