import json
from datetime import date, timedelta
from pathlib import Path
from typing import Annotated

from fastapi import FastAPI, HTTPException, Query, UploadFile
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from .db import connect, one, query
from .detection import Rule, configure, day_start
from .evidence import review
from .ingestion import MAX, ingest
from .notifications import deliver, queue
from .orchestration import pipeline

engine = connect()
app = FastAPI(title="KPI Sentinel · local synthetic retail", version="1.0")
P = "/api/v1"
Limit = Annotated[int, Query(ge=1, le=2000)]
Offset = Annotated[int, Query(ge=0)]


@app.exception_handler(ValueError)
async def invalid(request, exc):
    return JSONResponse({"detail": "Invalid operation or input"}, 422)


def required(row):
    if not row:
        raise HTTPException(404, "Not found")
    return dict(row)


def read(sql, **p):
    with engine.begin() as c:
        return [dict(r) for r in query(c, sql, **p)]


@app.get(P + "/health")
def health():
    return read("select count(*) as metrics from metric")[0]


@app.get(P + "/metrics")
def metrics():
    return read(
        "select * from metric join metric_series using(metric_id) order by metric_id,series_id"
    )


@app.get(P + "/rules")
def rules():
    return read("select * from detection_rule order by rule_id desc")


@app.post(P + "/metrics/{mid}/rules")
def change(mid: int, rule: Rule):
    with engine.begin() as c:
        return dict(configure(c, mid, rule))


@app.post(P + "/sources/{sid}/imports")
def upload(
    sid: int, file: UploadFile, day: date, count: int, complete: bool, correct: bool = False
):
    if not complete:
        raise HTTPException(422, "Complete daily snapshots only")
    data = file.file.read(MAX + 1)
    if len(data) > MAX:
        raise HTTPException(413, "5 MB maximum")
    with engine.begin() as c:
        return dict(
            ingest(c, sid, data, Path(file.filename or "").suffix.lower(), day, count, correct)
        )


@app.get(P + "/imports")
def imports():
    return read("""select ingestion_id,started_at,status,rows_read,rows_rejected,rows_valid,error_message,audit->>'day' as day,
    audit->'missing' as missing from ingestion_run order by ingestion_id desc limit 200""")


@app.get(P + "/imports/{rid}")
def report(rid: int):
    with engine.begin() as c:
        result = required(one(c, "select * from ingestion_run where ingestion_id=:r", r=rid))
        result["rejects"] = [
            dict(x)
            for x in query(
                c,
                "select row_number,error_code from ingestion_reject where ingestion_id=:r order by reject_id",
                r=rid,
            )
        ]
        return result


@app.get(P + "/series/{sid}/observations")
def trend(
    sid: int,
    start: date = date(1900, 1, 1),
    end: date = date(2200, 1, 1),
    limit: Limit = 500,
    offset: Offset = 0,
):
    return read(
        """select v.*,p.result->>'expected' as expected,p.result->>'lower_bound' as lower_bound,
    p.result->>'upper_bound' as upper_bound,p.result->>'skip' as reason from v_current_kpi v left join lateral
    (select parameters_snapshot->'result' as result from detection_run d join detection_rule r using(rule_id)
    where d.series_id=v.series_id and d.window_start=v.period_start and r.is_active
    and (parameters_snapshot->'point'->>'id')::bigint=v.observation_id order by detection_id desc limit 1) p on true
    where v.series_id=:s and v.period_start>=:a and v.period_start<:b order by period_start limit :n offset :o""",
        s=sid,
        a=day_start(start),
        b=day_start(end + timedelta(days=1)),
        n=limit,
        o=offset,
    )


@app.get(P + "/anomalies")
def events(
    metric: str = "",
    segment: str = "",
    severity: int = 0,
    status: str = "",
    start: date = date(1900, 1, 1),
    end: date = date(2200, 1, 1),
    limit: Limit = 500,
    offset: Offset = 0,
):
    return read(
        """select * from v_anomaly_register where (:m='' or code=:m) and (:g='' or segment_key=:g)
    and (:l=0 or severity=:l) and (:st='' or status=:st) and period_start>=:a and period_start<:b
    order by period_start desc, anomaly_id limit :n offset :o""",
        m=metric,
        g=segment,
        l=severity,
        st=status,
        a=day_start(start),
        b=day_start(end + timedelta(days=1)),
        n=limit,
        o=offset,
    )


@app.get(P + "/anomalies/{aid}")
def detail(aid: int):
    with engine.begin() as c:
        row = required(
            one(
                c,
                """select v.*,a.observation_id,a.detection_id,a.rule_id,o.revision,o.ingestion_id,
        i.file_hash,d.input_hash,d.parameters_snapshot,b.validation_status,b.summary_text
        from v_anomaly_register v join anomaly_event a using(anomaly_id)
        join kpi_observation o using(observation_id) join ingestion_run i using(ingestion_id)
        join detection_run d on d.detection_id=a.detection_id left join ai_summary b on b.anomaly_id=v.anomaly_id
        where v.anomaly_id=:i""",
                i=aid,
            )
        )
        row["summary"] = json.loads(row.pop("summary_text") or "{}")
        for key, sql in [
            ("reviews", "select * from event_review where anomaly_id=:i order by review_id"),
            (
                "evidence",
                "select * from anomaly_evidence where anomaly_id=:i order by abs(delta) desc",
            ),
        ]:
            row[key] = [dict(x) for x in query(c, sql, i=aid)]
        return row


class Action(BaseModel):
    action: str
    note: str = Field("", max_length=500)


@app.post(P + "/anomalies/{aid}/reviews")
def record(aid: int, body: Action):
    with engine.begin() as c:
        return dict(review(c, aid, body.action, body.note))


@app.post(P + "/runs/detection")
def run():
    return pipeline(engine)


@app.post(P + "/anomalies/{aid}/preview")
def preview(aid: int):
    with engine.begin() as c:
        created = len(queue(c, aid))
    return {"created": created, "worker": deliver(engine)}


@app.get(P + "/deliveries")
def deliveries():
    return read(
        "select *, 'a***@example.invalid' as destination from alert_delivery order by delivery_id desc limit 500"
    )


@app.post(P + "/deliveries/process")
def process():
    return {"result": deliver(engine)}
