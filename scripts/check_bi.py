"""Reconcile the actual Power BI Import SQL to both PostgreSQL reporting views."""

import itertools
import json
import re
from collections import Counter
from datetime import timedelta
from decimal import Decimal
from pathlib import Path

from kpi_intelligence.db import connect

ROOT = Path("powerbi")
MODEL = ROOT / "Sentinel.SemanticModel/model.bim"
REPORT = ROOT / "Sentinel.Report/definition"
KEYS = {
    "DimDate": "business_day",
    "DimMetric": "metric_id",
    "DimSeries": "series_id",
    "FactKPI": "observation_id",
    "FactAnomaly": "anomaly_id",
}
VIEWS = {"FactKPI": "v_current_kpi", "FactAnomaly": "v_anomaly_register"}


def read(path):
    return json.loads(path.read_bytes())


def check_bindings(tables):
    pages = read(REPORT / "pages/pages.json")["pageOrder"]
    count = 0
    for page in pages:
        folder = REPORT / "pages" / page
        assert read(folder / "page.json")["name"] == page
        boxes = []
        for path in folder.glob("visuals/*/visual.json"):
            doc = read(path)
            count += 1
            p = doc["position"]
            x, y = p["x"], p["y"]
            right, bottom = x + p["width"], y + p["height"]
            assert 0 <= x < right <= 1400 and 0 <= y < bottom <= 810
            assert all(
                x >= r or right <= lft or y >= b or bottom <= top for lft, top, r, b in boxes
            )
            boxes.append((x, y, right, bottom))
            for group in doc["visual"].get("query", {}).get("queryState", {}).values():
                for proj in group["projections"]:
                    ((kind, field),) = proj["field"].items()
                    tbl = field["Expression"]["SourceRef"]["Entity"]
                    members = tables[tbl][{"Column": "columns", "Measure": "measures"}[kind]]
                    assert field["Property"] in {item["name"] for item in members}, path
    assert len(pages) == 3 and count == 28
    return count


def import_rows(c, t):
    (part,) = t["partitions"]
    assert part["mode"] == "import"
    m = part["source"]["expression"]
    sql = re.fullmatch(
        r'PostgreSQL\.Database\("127\.0\.0\.1:55437", "sentinel", \[Query="([^"]+)"\]\)', m
    )[1]
    assert ";" not in sql and sql.startswith(("with ", "select "))
    result = c.exec_driver_sql(sql)
    assert list(result.keys()) == [col["sourceColumn"] for col in t["columns"]]
    rows = result.mappings().all()
    key = KEYS[t["name"]]
    data = {r[key]: dict(r) for r in rows}
    assert None not in data and len(data) == len(rows)
    return data


def main():
    model = read(MODEL)["model"]
    tables = {t["name"]: t for t in model["tables"]}
    assert set(tables) == set(KEYS)
    count = check_bindings(tables)
    rels = model["relationships"]
    assert len(rels) == 6
    assert {(r["fromTable"], r["toTable"], r["fromColumn"], r["toColumn"]) for r in rels} == {
        (fact, dim, key, key)
        for fact in VIEWS
        for dim, key in KEYS.items()
        if dim.startswith("Dim")
    }
    assert all(
        r["crossFilteringBehavior"] == "oneDirection"
        and r["fromCardinality"] == "many"
        and r["toCardinality"] == "one"
        for r in rels
    )
    with connect("reporter").begin() as c:
        c.exec_driver_sql("set transaction isolation level repeatable read, read only")
        data = {n: import_rows(c, t) for n, t in tables.items()}
        days = sorted(data["DimDate"])
        assert all(b - a == timedelta(days=1) for a, b in itertools.pairwise(days))
        for fact, view in VIEWS.items():
            raw = (
                c.exec_driver_sql(
                    f"select *, (period_start at time zone 'America/New_York')::date as business_day from public.{view}"
                )
                .mappings()
                .all()
            )
            assert {r[KEYS[fact]] for r in raw} == set(data[fact]) and len(raw) == len(data[fact])
            for r in raw:
                row = data[fact][r[KEYS[fact]]]
                for dim in ("DimMetric", "DimSeries", "DimDate"):
                    assert all(r[k] == v for k, v in data[dim][row[KEYS[dim]]].items())
                if fact == "FactAnomaly":
                    assert row["priority"] == {1: "1 Low", 2: "2 Medium", 3: "3 High"}[r.severity]
                    assert row["revision_state"] == (
                        "Current" if r.observation_is_current else "Superseded"
                    )
                assert all(
                    r[k] == v for k, v in row.items() if k not in ("priority", "revision_state")
                )
        totals = Counter()
        for r in data["FactKPI"].values():
            code = data["DimMetric"][r["metric_id"]]["code"]
            segment = data["DimSeries"][r["series_id"]]["segment_key"]
            if code in ("sales", "orders", "units"):
                totals[(segment, code)] += r["value"]
        baseline = c.exec_driver_sql("""select segment_key,code,sum(value) from public.v_current_kpi
        where code in ('sales','orders','units') group by 1,2""")
        assert dict(totals) == {(s, k): v for s, k, v in baseline}
        stats = Counter(
            (r["priority"], r["status"], r["revision_state"]) for r in data["FactAnomaly"].values()
        )
        print("PASS · visual bindings and canvas geometry", count)
        print("PASS · rows and keys", {k: len(v) for k, v in data.items()})
        print("PASS · additive totals by region")
        for (region, k), v in sorted(totals.items()):
            print(region, k, v.quantize(Decimal(".01")))
        print(
            "Findings by severity, review status and observation revision",
            dict(sorted(stats.items())),
        )
        print(
            "SQL and model structure only. Desktop refresh and DAX evaluation are separate checks."
        )


if __name__ == "__main__":
    main()
