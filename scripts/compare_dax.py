"""Check Desktop DAX outputs against the current PostgreSQL snapshot."""

import json
from collections import Counter
from datetime import date
from math import isclose
from pathlib import Path

from check_bi import KEYS, MODEL, import_rows, read

from kpi_intelligence.db import connect


def compare_imports(c, doc):
    names = {
        "FactKPI": "observations",
        "FactAnomaly": "events",
        "DimDate": "dates",
        "DimMetric": "metrics",
        "DimSeries": "series",
    }
    counts = {}
    for table in read(MODEL)["model"]["tables"]:
        name = table["name"]
        key = KEYS[name]

        def normalize(value):
            return value.isoformat() if isinstance(value, date) else value

        source = {normalize(k): v for k, v in import_rows(c, table).items()}
        rows = doc[names[name]]
        assert len(rows) == len(source) == len({row[key] for row in rows}), name
        for row in rows:
            expected = source[row[key]]
            assert expected.keys() <= row.keys(), name
            for col, value in expected.items():
                assert match(row[col], normalize(value)), (name, row[key], col)
        counts[name] = len(rows)
    print("PASS · all projected columns and primary keys", counts)


def match(a, b):
    if isinstance(b, (str, bool)) or b is None:
        return a == b
    return a is not None and isclose(float(a), float(b), abs_tol=1e-8, rel_tol=1e-12)


def main():
    doc = json.loads(Path(".local/dax.json").read_bytes())
    with connect("reporter").begin() as c:
        c.exec_driver_sql("set transaction isolation level repeatable read, read only")
        compare_imports(c, doc)
        points = (
            c.exec_driver_sql("""select (period_start at time zone 'America/New_York')::date as day,
        segment_key,code,value from v_current_kpi""")
            .mappings()
            .all()
        )
        events = (
            c.exec_driver_sql(
                """select *, (period_start at time zone 'America/New_York')::date as day from v_anomaly_register"""
            )
            .mappings()
            .all()
        )
    summary = {
        "points": len(points),
        "events": len(events),
        "current": sum(e.observation_is_current for e in events),
        "high": sum(e.severity == 3 for e in events),
        "open": sum(e.status == "open" for e in events),
    }
    for k in ("sales", "orders", "units"):
        summary[k] = sum(p.value for p in points if p.segment_key == "Overall" and p.code == k)
    for k in ("quality", "returns", "aov"):
        summary[k] = None
    for k, v in summary.items():
        assert match(doc["summary"][k], v), (k, v, doc["summary"][k])
    actual = {(r["business_day"], r["segment_key"]): r for r in doc["daily"]}
    assert len(actual) == len(doc["daily"])
    expected = {(str(p.day), p.segment_key, p.code): p.value for p in points}
    measured = {
        (d, s, k): v
        for (d, s), row in actual.items()
        for k, v in row.items()
        if k not in ("business_day", "segment_key") and v is not None
    }
    assert expected.keys() == measured.keys()
    for key, v in expected.items():
        assert match(measured[key], v), key
    findings = {r["anomaly_id"]: r for r in doc["events"]}
    assert len(findings) == len(events) == len(doc["events"])
    for e in events:
        found = findings[e.anomaly_id]
        assert found["business_day"] == str(e.day)
        for k in found.keys() & e.keys():
            assert match(found[k], e[k]), (e.anomaly_id, k)
    assert {
        (int(r["priority"][0]), r["status"]): r["n"] for r in doc["matrix"] if r["n"]
    } == Counter((e.severity, e.status) for e in events)
    print("PASS · native DAX totals and multi-day ratio blanks", doc["summary"])
    print(
        "PASS ·", len(measured), "daily KPI results across", len(actual), "day/region combinations"
    )
    print("PASS ·", len(events), "event records and severity/status matrix")


if __name__ == "__main__":
    main()
