import json
from datetime import datetime, timedelta
from threading import Event

from apscheduler.events import EVENT_JOB_ERROR, EVENT_JOB_EXECUTED
from apscheduler.schedulers.background import BackgroundScheduler

from kpi_intelligence.db import query
from kpi_intelligence.metrics import TZ
from kpi_intelligence.orchestration import register_jobs
from kpi_intelligence.sample import START, sample


def test_clock_trigger_restart(db, tmp_path):
    inbox = tmp_path / "incoming"
    inbox.mkdir()
    (inbox / "day.csv").write_bytes(sample(0))
    (inbox / "day.json").write_text(
        json.dumps({"day": str(START), "format": "csv", "count": 20, "complete": True})
    )
    for _ in range(2):
        scheduler = BackgroundScheduler(timezone=TZ)
        register_jobs(scheduler, db)
        completed = Event()
        outcomes = {}

        def recorded(event, results=outcomes, done=completed):
            results[event.job_id] = event.exception
            if len(results) == 2:
                done.set()

        scheduler.add_listener(recorded, EVENT_JOB_EXECUTED | EVENT_JOB_ERROR)
        scheduler.start(paused=True)
        try:
            job = scheduler.get_job("daily")
            assert job.next_run_time.hour == 6 and job.next_run_time.minute == 0
            assert scheduler.get_job("outbox").trigger.interval == timedelta(seconds=15)
            for job in scheduler.get_jobs():
                job.modify(next_run_time=datetime.now(TZ) + timedelta(seconds=1))
            scheduler.resume()
            assert completed.wait(45)
            assert outcomes == {"daily": None, "outbox": None}
        finally:
            scheduler.shutdown()
    with db.begin() as c:
        assert query(c, "select count(*) n from ingestion_run").first().n == 1
        assert query(c, "select count(*) n from detection_run").first().n == 18
    assert len((tmp_path / "pipeline.jsonl").read_text().splitlines()) == 2
