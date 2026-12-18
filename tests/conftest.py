import pytest

from kpi_intelligence.db import connect
from kpi_intelligence.ingestion import seed


@pytest.fixture
def db(tmp_path, monkeypatch):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    admin = connect("postgres")
    if admin.url.database != "sentinel_test":
        pytest.fail("Set DB_NAME=sentinel_test. Tests reset only the dedicated test database.")
    with admin.begin() as c:
        c.exec_driver_sql("truncate data_source restart identity cascade")
    engine = connect()
    with engine.begin() as c:
        seed(c)
    return engine
