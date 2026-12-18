import functools
import json
import operator
from decimal import Decimal as D

from .db import lock, one, query
from .metrics import REGIONS
from .summaries import summarize


def comparisons(c, event):
    snap = event.parameters_snapshot
    points = [snap["point"], *snap["history"]]
    batches = {
        b.ingestion_id: b.audit
        for b in query(
            c,
            "select ingestion_id,audit from ingestion_run where ingestion_id=any(:ids)",
            ids=[p["ingestion"] for p in points],
        )
    }
    audits = [batches[p["ingestion"]] for p in points]

    def add(label, unit, x, base, method, ids):
        ref = {
            "days": [p["day"] for p in points],
            "observations": ids,
            "imports": [p["ingestion"] for p in points],
            "prior_count": len(points) - 1,
        }
        query(
            c,
            """insert into anomaly_evidence(anomaly_id,factor,unit,actual,baseline,delta,method,source_ref)
            values(:id,:label,:unit,:x,:base,:delta,:method,cast(:ref as jsonb))""",
            id=event.anomaly_id,
            label=label,
            unit=unit,
            x=x,
            base=base,
            delta=x - base,
            method=method,
            ref=json.dumps(ref),
        )

    ids = [p["id"] for p in points]
    add(event.code, event.unit, event.actual, event.expected, "rule reference", ids)
    if len(points) == 1:
        return
    code = event.code
    if code in ("sales", "units", "orders") and event.segment_key == "Overall":
        groups = [
            [a["observations"].get(region + "." + code) for a in audits] for region in REGIONS[1:]
        ]
        if any(None in g for g in groups):
            return
        vals = {
            x.observation_id: x.value
            for x in query(
                c,
                "select observation_id,value from kpi_observation where observation_id=any(:ids)",
                ids=functools.reduce(operator.iadd, groups, []),
            )
        }
        if not all(sum(vals[g[i]] for g in groups) == D(p["value"]) for i, p in enumerate(points)):
            raise ValueError("Reconciliation")
        for region, g in zip(REGIONS[1:], groups):
            add(
                region,
                event.unit,
                vals[g[0]],
                sum(vals[k] for k in g[1:]) / (len(g) - 1),
                "region vs prior mean",
                g,
            )
    if code in ("returns", "quality", "aov"):
        num, den = {
            "returns": ("returned", "eligible"),
            "aov": ("completed", "orders"),
            "quality": ("valid", "read"),
        }[code]
        parts = [a["components"][event.segment_key] for a in audits]

        def values(key):
            return [D(a[key]) for a in parts]

        n, d = values(num), values(den)
        for key, v in [(num, n), (den, d)]:
            add(
                key,
                "USD" if key == "completed" else "count",
                v[0],
                sum(v[1:]) / (len(v) - 1),
                "component mean",
                ids,
            )
        add(
            "pooled " + code,
            event.unit,
            event.actual,
            sum(n[1:]) / sum(d[1:]) * (1 if code == "aov" else 100),
            "weighted comparison",
            ids,
        )


def enrich(c, provider=None):
    lock(c)
    for e in query(
        c,
        """select v.*,r.parameters_snapshot from v_anomaly_register v join anomaly_event a using(anomaly_id)
        join detection_run r on a.detection_id=r.detection_id where not exists
        (select from ai_summary s where s.anomaly_id=v.anomaly_id)""",
    ).all():
        comparisons(c, e)
        rows = query(
            c,
            "select * from anomaly_evidence where anomaly_id=:i order by abs(delta) desc,evidence_id",
            i=e.anomaly_id,
        ).all()
        summarize(c, e, rows, provider)


def review(c, aid, action, note):
    lock(c)
    event = one(c, "select status from anomaly_event where anomaly_id=:i for update", i=aid)
    allowed = {
        "open": ["acknowledged", "resolved", "dismissed"],
        "acknowledged": ["resolved", "dismissed"],
        "resolved": ["reopened"],
        "dismissed": ["reopened"],
    }
    if not event or action not in allowed[event.status] or len(note) > 500:
        raise ValueError("Invalid transition")
    query(
        c,
        "update anomaly_event set status=:s where anomaly_id=:i",
        s="open" if action == "reopened" else action,
        i=aid,
    )
    return one(
        c,
        """insert into event_review(anomaly_id,reviewer,action,note) values(:i,'local-analyst',:a,:n) returning *""",
        i=aid,
        a=action,
        n=note,
    )
