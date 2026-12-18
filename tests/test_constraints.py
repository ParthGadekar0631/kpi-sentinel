import pytest
from sqlalchemy.exc import IntegrityError

from kpi_intelligence.db import connect, query
from kpi_intelligence.detection import Rule, configure, detect
from kpi_intelligence.evidence import enrich, review
from kpi_intelligence.ingestion import ingest
from kpi_intelligence.notifications import queue
from kpi_intelligence.sample import START, sample


def test_every_key(db):
    # Copy real seeded rows into a temp relation with one actual definition at a time.
    # This avoids overlapping constraints hiding a broken composite key.
    with db.begin() as c:
        ingest(c, 1, sample(0), ".csv", START, 20)
        ingest(c, 1, b"bad", ".csv", START, 1)
        configure(c, 1, Rule(method="threshold", upper=1, alert_enabled=True))
        detect(c)
        enrich(c)
        queue(c, 1)
        review(c, 1, "acknowledged", "fixture")
    with connect("postgres").connect() as c:  # roll back all isolated tables
        keys = c.exec_driver_sql("""select conrelid::regclass::text as tbl,contype as kind, pg_get_constraintdef(oid) as definition from pg_constraint
        where connamespace='public'::regnamespace and contype in ('f','u')""").all()
        assert len(keys) == 39
        for idx, (tbl, kind, definition) in enumerate(keys):
            temp = f"test_key{idx}"
            assert (
                c.exec_driver_sql(f"create table {temp} as select * from {tbl} limit 1").rowcount
                == 1
            )
            c.exec_driver_sql(f"alter table {temp} add constraint isolated_{idx} {definition}")
            if kind == "f":
                col = definition.split("(")[1].split(")")[0].split(",")[-1].strip()
                statement = f"update {temp} set {col}=-1"
            else:
                statement = f"insert into {temp} select * from {temp}"
            with pytest.raises(IntegrityError) as error, c.begin_nested():
                c.exec_driver_sql(statement)
            assert error.value.orig.diag.constraint_name == f"isolated_{idx}"
        for stmt in [
            "insert into kpi_observation(series_id,metric_id,source_id,ingestion_id,period_start,value,revision) select series_id,metric_id,source_id,ingestion_id,period_start,value,2 from kpi_observation limit 1",
            "update detection_rule set is_active=true where not is_active",
        ]:
            if stmt.startswith("update"):
                configure(c, 1, Rule())
            with pytest.raises(IntegrityError), c.begin_nested():
                query(c, stmt)
        assert query(c, "select count(*) n from v_anomaly_register").first().n == 3
        assert query(c, "select count(*) n from v_current_kpi").first().n == 18
