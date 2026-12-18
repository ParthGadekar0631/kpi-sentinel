import json
from collections import defaultdict
from datetime import timedelta
from decimal import Decimal as D
from typing import Literal

import numpy as np
from pydantic import BaseModel, ConfigDict, Field, model_validator

from .db import lock, one, query
from .ingestion import digest
from .metrics import TZ


class Rule(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    method: Literal["rolling_z", "iqr", "threshold"] = "rolling_z"
    window: int = Field(28, ge=2, le=365)
    minimum: int = Field(14, ge=2)
    cutoff: float = Field(3, gt=0, le=100)
    medium: float = 4
    high: float = 5
    lower: float | None = Field(None, ge=-1e14, le=1e14)
    upper: float | None = Field(None, ge=-1e14, le=1e14)
    direction: Literal["both", "above", "below"] = "both"
    alert_enabled: bool = False

    @model_validator(mode="after")
    def valid(self):
        if self.minimum > self.window or not 0 < self.medium < self.high:
            raise ValueError("bands")
        if self.method == "threshold":
            if self.lower is None and self.upper is None:
                raise ValueError("bounds")
            if self.lower is not None and self.upper is not None and self.upper <= self.lower:
                raise ValueError("order")
        elif self.medium <= self.cutoff:
            raise ValueError("score bands")
        return self


def score(rule, x, history):
    h = np.asarray(history[-rule.window :], dtype=float)
    x = float(x)
    if rule.method == "threshold":
        lo, hi = rule.lower, rule.upper
        ref = lo if lo is not None and (x < lo or hi is None) else hi
        magnitude = max(0, (lo - x) if lo is not None else 0, (x - hi) if hi is not None else 0)
        flag = magnitude > 0
    else:
        if len(h) < rule.minimum:
            return {"skip": "insufficient_history"}
        if rule.method == "rolling_z":
            ref = float(h.mean())
            scale = float(h.std(ddof=1))
            if not scale or h.max() == h.min():
                return {"skip": "constant"}
            lo, hi = ref - rule.cutoff * scale, ref + rule.cutoff * scale
            magnitude = abs(x - ref) / scale
            flag = magnitude >= rule.cutoff
        else:
            q1, ref, q3 = map(float, np.quantile(h, [0.25, 0.5, 0.75]))
            scale = q3 - q1
            if not scale:
                return {"skip": "zero_iqr"}
            lo, hi = q1 - rule.cutoff * scale, q3 + rule.cutoff * scale
            magnitude = max(0, q1 - x, x - q3) / scale
            flag = x < lo or x > hi
    direction = "above" if x > ref else "below"
    return {
        "expected": ref,
        "lower_bound": lo,
        "upper_bound": hi,
        "score": magnitude,
        "change_pct": 100 * (x - ref) / abs(ref) if ref else None,
        "direction": direction,
        "severity": 1 + int(magnitude >= rule.medium) + int(magnitude >= rule.high)
        if flag and rule.direction in ("both", direction)
        else 0,
    }


def configure(c, mid, rule):
    lock(c)
    if not one(c, "select 1 from metric where metric_id=:m", m=mid):
        raise ValueError("metric")
    query(c, "update detection_rule set is_active=false where metric_id=:m and is_active", m=mid)
    return one(
        c,
        """insert into detection_rule(metric_id,rule_name,version,method,parameters,baseline_window,min_history)
    select :m,'primary',coalesce(max(version),0)+1,:method,cast(:p as jsonb),:w,:n from detection_rule where metric_id=:m returning *""",
        m=mid,
        method=rule.method,
        p=rule.model_dump_json(),
        w=rule.window,
        n=rule.minimum,
    )


def defaults(c):
    lock(c)
    for m in query(
        c,
        "select * from metric where not exists(select from detection_rule r where r.metric_id=metric.metric_id)",
    ).all():
        configure(c, m.metric_id, Rule(alert_enabled=m.code == "sales"))


def detect(c):
    lock(c)
    defaults(c)
    rules = {x.metric_id: x for x in query(c, "select * from detection_rule where is_active")}
    batches = {
        x.audit["day"]: x
        for x in query(
            c,
            "select ingestion_id,audit,file_hash from ingestion_run where status='succeeded' order by finished_at",
        )
    }
    inputs = defaultdict(dict)
    for row in query(c, "select * from v_current_kpi order by period_start"):
        d = row.period_start.astimezone(TZ).date()
        b = batches[str(d)]
        inputs[row.series_id][d] = {
            "id": row.observation_id,
            "day": str(d),
            "value": str(row.value),
            "revision": row.revision,
            "ingestion": b.ingestion_id,
            "hash": b.file_hash,
            "metric": row.metric_id,
        }
    known = {x.input_hash for x in query(c, "select input_hash from detection_run")}
    evaluated = {
        (r.series_id, r.rule_id, r.window_start.astimezone(TZ).date())
        for r in query(c, "select series_id,rule_id,window_start from detection_run")
    }
    made = 0
    for series, points in inputs.items():
        for day, point in points.items():
            m = point["metric"]
            r = rules[m]
            rule = Rule(**r.parameters)
            history = [
                points[day - timedelta(days=i)]
                for i in range(rule.window, 0, -1)
                if day - timedelta(days=i) in points
            ]
            snapshot = {
                "rule": r.rule_id,
                "config": r.parameters,
                "point": point,
                "history": history,
                "algorithm": "v1",
            }
            fingerprint = digest(json.dumps(snapshot, sort_keys=True).encode())
            if fingerprint in known:
                continue
            result = score(rule, point["value"], [p["value"] for p in history])
            snapshot["result"] = result
            snapshot["audit_only"] = (series, r.rule_id, day) in evaluated or batches[
                str(day)
            ].audit["correction"]
            flagged = bool(result.get("severity"))
            run = one(
                c,
                """insert into detection_run(rule_id,series_id,metric_id,window_start,window_end,input_hash,
            algorithm_version,status,parameters_snapshot,finished_at,observations_scanned,anomalies_found)
            values(:r,:s,:m,:t,:end,:h,'v1',:status,cast(:p as jsonb),clock_timestamp(),1,:n) returning detection_id""",
                r=r.rule_id,
                s=series,
                m=m,
                t=day_start(day),
                end=day_start(day + timedelta(days=1)),
                h=fingerprint,
                status="insufficient_history"
                if result.get("skip") == "insufficient_history"
                else "succeeded",
                p=json.dumps(snapshot),
                n=int(flagged),
            )
            if flagged:
                event = one(
                    c,
                    """insert into anomaly_event(detection_id,rule_id,series_id,metric_id,observation_id,actual,
                expected,lower_bound,upper_bound,score,change_pct,direction,severity)
                values(:run,:r,:s,:m,:id,:x,:expected,:lower_bound,:upper_bound,:score,:change_pct,:direction,:severity)
                on conflict(observation_id,rule_id) do nothing returning anomaly_id""",
                    run=run.detection_id,
                    r=r.rule_id,
                    s=series,
                    m=m,
                    id=point["id"],
                    x=D(point["value"]),
                    **result,
                )
                made += int(event is not None)
    return made


def day_start(day):
    from datetime import datetime, time

    return datetime.combine(day, time.min, TZ)
