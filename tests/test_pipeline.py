from concurrent.futures import ThreadPoolExecutor
from datetime import date
from decimal import Decimal
from io import BytesIO
from pathlib import Path

from openpyxl import Workbook

from kpi_intelligence.db import query
from kpi_intelligence.ingestion import ingest, validate

data = Path("data/sample/hand.csv").read_bytes()
day = date(2024, 3, 10)


def test_fixture(db):
    def run(_):
        with db.begin() as c:
            return ingest(c, 1, data, ".csv", day, 5)["ingestion_id"]

    with ThreadPoolExecutor(2) as pool:
        assert list(pool.map(run, range(2))) == [1, 1]
    with db.begin() as c:
        values = {
            x.code: x.value
            for x in query(c, "select * from v_current_kpi where segment_key='Overall'")
        }
        assert values == {
            "sales": 27,
            "orders": 2,
            "units": 4,
            "quality": 100,
            "returns": Decimal("33.33333333"),
            "aov": 15,
        }
        new = data.replace(b",10,", b",11,")
        assert ingest(c, 1, new, ".csv", day, 5)["status"] == "failed"
        assert ingest(c, 1, new, ".csv", day, 5, True)["status"] == "succeeded"
        assert len(query(c, "select * from kpi_observation where revision=2").all()) == 4
        assert (
            ingest(c, 1, b"\n".join(data.splitlines()[:-1]), ".csv", day, 4, True)["status"]
            == "failed"
        )
        run = ingest(c, 1, data.replace(b"completed", b"cancelled"), ".csv", day, 5, True)
        assert "Overall.aov" in run.audit["missing"]
        assert not query(c, "select * from v_current_kpi where code='aov'").all()


def test_rollback(db):
    with db.connect() as c:
        ingest(c, 1, data, ".csv", day, 5)
        c.rollback()
        assert not query(c, "select * from ingestion_run").all()
        assert not query(c, "select * from kpi_observation").all()


def test_bad():
    for bad in [
        b"junk",
        data.replace(b"12:00", b"02:30"),
        data.replace(b",10,2,", b",10,99,"),
        data.replace(b"A,2", b"A,1"),
        data.replace(b"completed", b"oops"),
    ]:
        assert validate(bad, ".csv", day)[1]
    assert validate(data, ".xlsx", day)[1]
    book = Workbook()
    for row in data.decode().splitlines():
        book.active.append(row.split(","))
    stream = BytesIO()
    book.save(stream)
    assert len(validate(stream.getvalue(), ".xlsx", day)[0]) == 5
    book.active["A2"] = "=1+1"
    stream = BytesIO()
    book.save(stream)
    assert validate(stream.getvalue(), ".xlsx", day)[1]
