import csv
import io
import json
import os
import re
import zipfile
from datetime import UTC, datetime, time
from decimal import Decimal
from hashlib import sha256
from pathlib import Path

from openpyxl import load_workbook
from pydantic import ValidationError

from .db import lock, one, query
from .metrics import CATALOG, REGIONS, TZ, Line, aggregate
from .sample import HEADER

MAX = 5 * 1024**2


def digest(data):
    return sha256(data).hexdigest()


def seed(c):
    lock(c)
    query(
        c,
        """insert into data_source(name,source_type,timezone,cadence,schema_config)
    values('Retail','csv','America/New_York','daily','{"formats":["csv","xlsx"]}') on conflict do nothing""",
    )
    sid = one(c, "select source_id from data_source where name='Retail'")["source_id"]
    for code, (name, unit, agg, formula) in CATALOG.items():
        query(
            c,
            """insert into metric(source_id,code,name,unit,aggregation,frequency,direction,formula)
        values(:sid,:code,:name,:unit,:agg,'daily',:direction,:formula) on conflict do nothing""",
            sid=sid,
            code=code,
            name=name,
            unit=unit,
            agg=agg,
            formula=formula,
            direction="lower_better" if code == "returns" else "higher_better",
        )
        for region in REGIONS:
            query(
                c,
                """insert into metric_series(metric_id,segment_key,dimensions)
            select metric_id,:region,cast(:dims as jsonb) from metric where code=:code and source_id=:sid on conflict do nothing""",
                region=region,
                dims=json.dumps({} if region == "Overall" else {"region": region}),
                code=code,
                sid=sid,
            )
    return sid


def decode(data, ext):
    if ext == ".csv":
        return list(csv.reader(io.StringIO(data.decode("utf-8-sig")), strict=True))
    if ext != ".xlsx":
        raise ValueError()
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        if (
            len(z.filelist) > 100
            or sum(x.file_size for x in z.filelist) > 20 * 1024**2
            or any(x.filename.lower().endswith(".bin") for x in z.filelist)
        ):
            raise ValueError()
    book = load_workbook(io.BytesIO(data), read_only=True, keep_links=False)
    try:
        if len(book.sheetnames) != 1:
            raise ValueError()
        sheet = book.active
        sheet.reset_dimensions()
        result = []
        for row in sheet.rows:
            if len(result) > 50000 or len(row) > 10 or any(x.data_type == "f" for x in row):
                raise ValueError()
            result.append([str(x.value) if x.value is not None else "" for x in row])
        return result
    finally:
        book.close()


def validate(data, ext, day):
    try:
        table = decode(data, ext)
    except Exception:  # noqa: BLE001 - quarantine malformed parser input
        return [], [(None, "invalid_format")], 0
    if not table or table[0] != HEADER.split(","):
        return [], [(None, "schema")], max(0, len(table) - 1)
    rows = []
    errors = []
    keys = set()
    orders = {}
    for i, fields in enumerate(table[1:], 2):
        try:
            raw = dict(zip(table[0], fields, strict=True))
            if not re.match(r"^\d{4}-\d\d-\d\d[T ]\d\d:", raw["transaction_at"]):
                raise ValueError()
            x = Line(**raw)
            if x.transaction_at.astimezone(TZ).date() != day:
                raise ValueError()
            key = x.transaction_id, x.line_id
            state = x.status, x.region
            if key in keys or orders.setdefault(key[0], state) != state:
                errors.append((i, "duplicate_or_inconsistent"))
                continue
            keys.add(key)
            rows.append(x)
        except (ValidationError, ValueError, OverflowError):
            errors.append((i, "invalid_line"))
    return rows, errors, len(table) - 1


def ingest(c, sid, data, ext, day, count, correct=False):
    lock(c)
    if len(data) > MAX or ext not in (".csv", ".xlsx"):
        raise ValueError("Envelope")
    if not one(c, "select 1 from data_source where source_id=:s and is_active", s=sid):
        raise ValueError("Source")
    h = digest(data)
    old = one(c, "select * from ingestion_run where source_id=:s and file_hash=:h", s=sid, h=h)
    if old and old["status"] == "succeeded":
        return old
    folder = Path(os.getenv("DATA_DIR", "data/private")) / c.engine.url.database
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / h
    if not path.exists():
        path.write_bytes(data)
    if digest(path.read_bytes()) != h:
        raise ValueError("Artifact mismatch")
    rid = one(
        c,
        """insert into ingestion_run(source_id,file_hash,storage_ref,status)
    values(:s,:h,:h,'running') on conflict(source_id,file_hash) do update set status='running'
    returning ingestion_id""",
        s=sid,
        h=h,
    )["ingestion_id"]
    rows, errors, total = validate(data, ext, day)
    start = datetime.combine(day, time.min, TZ).astimezone(UTC)
    keys = digest(json.dumps(sorted((x.transaction_id, x.line_id) for x in rows)).encode())
    prior = one(
        c,
        """select audit from ingestion_run where status='succeeded' and source_id=:s and audit->>'day'=:d order by finished_at desc limit 1""",
        s=sid,
        d=str(day),
    )
    if not total or total != count or total > 50000:
        errors.append((None, "incomplete"))
    if day >= datetime.now(TZ).date():
        errors.append((None, "unclosed"))
    if prior and (not correct or prior["audit"]["keys"] != keys):
        errors.append((None, "overlap"))
    audit = {
        "day": str(day),
        "keys": keys,
        "count": count,
        "format": ext,
        "correction": bool(prior),
        "missing": [],
        "components": {},
        "observations": {},
    }
    for i, code in errors:
        query(
            c,
            "insert into ingestion_reject(ingestion_id,row_number,error_code) values(:r,:i,:code)",
            r=rid,
            i=i,
            code=code,
        )
    if not errors:
        for region in REGIONS:
            group = [x for x in rows if region == "Overall" or x.region == region]
            vals, parts = aggregate(group, len(group))
            audit["components"][region] = parts
            for s in query(
                c,
                """select series_id,metric_id,code from metric_series join metric using(metric_id)
            where segment_key=:region and source_id=:sid""",
                region=region,
                sid=sid,
            ).all():
                params = {"t": start, "s": s["series_id"]}
                prev = one(
                    c,
                    "select * from kpi_observation where series_id=:s and period_start=:t order by revision desc limit 1",
                    **params,
                )
                val = vals[s["code"]] if group else None
                key = region + "." + s["code"]
                if val is not None:
                    val = Decimal(val).quantize(Decimal(".00000001"))
                if prev and prev["is_current"]:
                    if prev["value"] == val and prev["sample_count"] == len(group):
                        audit["observations"][key] = prev["observation_id"]
                        continue
                    query(
                        c,
                        "update kpi_observation set is_current=false where observation_id=:id",
                        id=prev["observation_id"],
                    )
                if val is None:
                    audit["missing"].append(key)
                    continue
                audit["observations"][key] = one(
                    c,
                    """insert into kpi_observation(series_id,period_start,metric_id,source_id,ingestion_id,value,sample_count,revision)
                values(:s,:t,:m,:sid,:r,:v,:n,:rev) returning observation_id""",
                    **params,
                    m=s["metric_id"],
                    sid=sid,
                    r=rid,
                    v=val,
                    n=len(group),
                    rev=prev["revision"] + 1 if prev else 1,
                )["observation_id"]
    return one(
        c,
        """update ingestion_run set status=:st,rows_read=:total,rows_valid=:valid,rows_rejected=:bad,
    audit=cast(:a as jsonb),error_message=:err,finished_at=clock_timestamp() where ingestion_id=:rid returning *""",
        st="failed" if errors else "succeeded",
        total=total,
        valid=len(rows),
        bad=total - len(rows),
        a=json.dumps(audit),
        err=errors[0][1] if errors else None,
        rid=rid,
    )
