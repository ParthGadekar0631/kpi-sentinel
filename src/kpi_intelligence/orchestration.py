import json
import os
from datetime import date
from pathlib import Path

from apscheduler.schedulers.blocking import BlockingScheduler

from .db import connect, one
from .detection import detect
from .evidence import enrich
from .ingestion import MAX, ingest
from .metrics import TZ
from .notifications import deliver, queue
from .summaries import local_model


def pipeline(engine):
    from datetime import UTC, datetime

    root = Path(os.getenv("DATA_DIR", "data/private"))
    root.mkdir(exist_ok=True, parents=True)
    result = {"status": "failed"}
    try:
        result = execute(engine)
        return result
    finally:
        with (root / "pipeline.jsonl").open("a", encoding="utf8") as f:
            print(json.dumps({"time": datetime.now(UTC).isoformat(), **result}), file=f)


def execute(engine):
    with engine.begin() as c:
        if not one(c, "select pg_try_advisory_xact_lock(40291) as acquired").acquired:
            return {"busy": True}
        folder = Path(os.getenv("DATA_DIR", "data/private")) / "incoming"
        for manifest in sorted(folder.glob("*.json")):
            if manifest.is_symlink() or manifest.stat().st_size > 1024:
                raise ValueError("manifest")
            config = json.loads(manifest.read_bytes())
            if config["format"] not in ("csv", "xlsx") or type(config["count"]) is not int:
                raise ValueError("format")
            path = manifest.with_suffix("." + config["format"])
            if path.is_symlink() or path.stat().st_size > MAX or config["complete"] is not True:
                raise ValueError("file")
            ingest(
                c,
                1,
                path.read_bytes(),
                path.suffix,
                date.fromisoformat(config["day"]),
                config["count"],
            )
        n = detect(c)
        enrich(c, local_model if os.getenv("LLM_ENABLED") == "true" else None)
        queued = queue(c)
        return {"events": n, "deliveries": len(queued)}


def drain(engine):
    while deliver(engine):
        pass


def register_jobs(scheduler, engine):
    scheduler.add_job(
        pipeline, "cron", hour=6, args=[engine], max_instances=1, coalesce=True, id="daily"
    )
    scheduler.add_job(drain, "interval", seconds=15, args=[engine], max_instances=1, id="outbox")


if __name__ == "__main__":
    engine = connect()
    if os.getenv("SCHEDULE_ENABLED") == "true":
        scheduler = BlockingScheduler(timezone=TZ)
        register_jobs(scheduler, engine)

        scheduler.start()
    else:
        print(pipeline(engine))
        drain(engine)
