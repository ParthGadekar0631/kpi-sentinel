import json
from datetime import timedelta

import pytest

from kpi_intelligence.db import query
from kpi_intelligence.detection import Rule, configure, detect
from kpi_intelligence.evidence import enrich, review
from kpi_intelligence.ingestion import ingest
from kpi_intelligence.sample import START, sample
from kpi_intelligence.summaries import render


def test_validation():
    facts = {
        "metric": "sales",
        "segment": "East",
        "day": "today",
        "severity": 1,
        "evidence": [
            {
                "id": 1,
                "factor": "sales",
                "method": "mean",
                "actual": "10",
                "baseline": "1",
                "unit": "USD",
                "delta": "9",
            }
        ],
    }
    ok = lambda p: json.dumps(json.loads(p)["template"])
    assert render(facts, ok)[1] == "validated"
    for bad in [
        lambda p: "!",
        lambda p: ok(p).replace("USD", "EUR"),
        lambda p: ok(p).replace("10", "11"),
        lambda p: ok(p).replace("1", "3"),
        lambda p: (_ for _ in ()).throw(TimeoutError()),
    ]:
        assert render(facts, bad)[1] == "fallback"


def test_review(db):
    with db.begin() as c:
        for i in range(2):
            ingest(c, 1, sample(i), ".csv", START + timedelta(days=i), 20)
        for mid in (1, 3):
            configure(c, mid, Rule(method="threshold", upper=1))
        detect(c)
        enrich(c)
        assert query(c, "select * from anomaly_evidence where method='weighted comparison'").first()
        assert query(c, "select * from anomaly_evidence where factor='West'").first()
        for a in ("acknowledged", "resolved", "reopened", "dismissed"):
            review(c, 1, a, "checked")
        with pytest.raises(ValueError):
            review(c, 1, "resolved", "")
        assert len(query(c, "select * from event_review").all()) == 4
