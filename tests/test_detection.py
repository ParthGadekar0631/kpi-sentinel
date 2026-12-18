from datetime import timedelta

import pytest

from kpi_intelligence.db import query
from kpi_intelligence.detection import Rule, configure, detect, score
from kpi_intelligence.ingestion import ingest
from kpi_intelligence.sample import START, sample


def test_rules():
    h = [1, 2, 3]
    z = Rule(minimum=3)
    assert score(z, 5, h)["severity"] == 1
    assert score(z, -3, h)["severity"] == 3
    assert score(z, 1, h)["severity"] == 0
    assert score(z, 3, [])["skip"]
    assert score(z, 5, [1] * 15)["skip"]
    assert score(Rule(direction="above", minimum=3), -3, h)["severity"] == 0
    i = Rule(method="iqr", minimum=3, cutoff=1.5)
    assert score(i, 4, h)["severity"] == 0
    assert score(i, 5, h)["severity"] == 1
    assert score(i, 5, [1] * 15)["skip"]
    assert score(Rule(method="threshold", lower=0), -1, [])["change_pct"] is None
    with pytest.raises(ValueError):
        Rule(method="threshold")


def test_history(db):
    with db.begin() as c:
        for i in range(16):
            ingest(
                c,
                1,
                sample(i) if i != 14 else sample(i).replace(b"Web,1,", b"Web,8,"),
                ".csv",
                START + timedelta(days=i),
                20,
            )
        assert detect(c) > 0
        assert detect(c) == 0
        for run in query(c, "select parameters_snapshot as p from detection_run"):
            assert all(x["day"] < run.p["point"]["day"] for x in run.p["history"])
        before = query(c, "select * from anomaly_event order by anomaly_id").first()
        ingest(c, 1, sample(0).replace(b"Web,1,", b"Web,2,"), ".csv", START, 20, True)
        detect(c)
        assert query(
            c, "select * from detection_run where (parameters_snapshot->>'audit_only')::boolean"
        ).first()
        assert before == query(c, "select * from anomaly_event order by anomaly_id").first()
        assert configure(c, 1, Rule()).version == 2
        assert query(c, "select * from v_anomaly_register where rule_version=1").first()
