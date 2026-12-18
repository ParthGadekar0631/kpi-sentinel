from kpi_intelligence.db import connect


def test_schema():
    with connect("postgres").begin() as c:
        assert c.engine.url.database == "sentinel_test"
        keys = c.exec_driver_sql(
            """select conrelid::regclass::text,contype,convalidated from pg_constraint where connamespace='public'::regnamespace and conrelid::regclass::text!='alembic_version'"""
        ).all()
        assert all(x[2] for x in keys)
        assert [sum(x[1] == t for x in keys) for t in "pfu"] == [14, 19, 20]
        indexes = c.exec_driver_sql(
            "select indexname from pg_indexes where schemaname='public' and indexdef like '%%WHERE%%'"
        ).scalars()
        assert {"uq_observation_current", "uq_rule_active_version"} <= set(indexes)
    with connect("reporter").begin() as c:
        for view in ["v_current_kpi", "v_anomaly_register"]:
            c.exec_driver_sql("select * from " + view + " limit 1")
        assert not c.exec_driver_sql("select has_table_privilege('metric','select')").scalar()
