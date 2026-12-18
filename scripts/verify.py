from kpi_intelligence.db import connect, one, query
from kpi_intelligence.detection import Rule, score

with connect().begin() as c:
    expected = one(
        c,
        """select (select count(*) from kpi_observation where is_current) as points,
    (select sum(value) from kpi_observation o join metric m using(metric_id) join metric_series s using(series_id,metric_id) where o.is_current and m.code='sales' and segment_key='Overall') as sales,
    (select count(*) from anomaly_event) as events""",
    )
    runs = 0
    for row in query(c, "select parameters_snapshot as p from detection_run"):
        p = row.p
        assert (
            score(Rule(**p["config"]), p["point"]["value"], [v["value"] for v in p["history"]])
            == p["result"]
        )
        runs += 1
with connect("reporter").begin() as c:
    actual = one(
        c,
        """select count(*) as points,sum(value) filter(where code='sales' and segment_key='Overall') as sales,
    (select count(*) from v_anomaly_register) as events from v_current_kpi""",
    )
    assert actual == expected
    print(dict(actual), runs, "runs replayed")
