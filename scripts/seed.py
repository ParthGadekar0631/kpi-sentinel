from datetime import timedelta

from kpi_intelligence.db import connect
from kpi_intelligence.ingestion import ingest, seed
from kpi_intelligence.sample import START, sample

engine = connect()
with engine.begin() as c:
    sid = seed(c)
for i in range(60):
    with engine.begin() as c:
        result = ingest(c, sid, sample(i), ".csv", START + timedelta(days=i), 20)
        if result.status != "succeeded":
            raise RuntimeError(result.error_message)
print("60 synthetic days ready")
