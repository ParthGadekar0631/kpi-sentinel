import json
import os
import smtplib
from email.message import EmailMessage

from .db import lock, one, query
from .summaries import number

RECIPIENT = "analyst@example.invalid"


def queue(c, preview=None):
    lock(c)
    query(
        c,
        """insert into alert_subscription(metric_id,recipient,minimum_severity)
        select metric_id,:to,2 from metric where code='sales' on conflict do nothing""",
        to=RECIPIENT,
    )
    return query(
        c,
        """insert into alert_delivery(anomaly_id,subscription_id,metric_id,summary_id,status,last_error)
    select a.anomaly_id,s.subscription_id,a.metric_id,b.summary_id,
    case when s.is_active and a.severity>=s.minimum_severity then 'queued' else 'suppressed' end,
    case when not s.is_active or a.severity<s.minimum_severity then 'subscription filter' end
    from anomaly_event a join detection_rule r using(rule_id,metric_id)
    join alert_subscription s using(metric_id) join ai_summary b using(anomaly_id)
    join kpi_observation o on o.observation_id=a.observation_id
    join ingestion_run i on i.ingestion_id=o.ingestion_id
    where s.recipient=:to and r.is_active and (r.parameters->>'alert_enabled')::boolean and o.is_current
    and a.status='open' and (a.anomaly_id=:preview or
      (:live and (o.period_start at time zone 'America/New_York')::date=(now() at time zone 'America/New_York')::date-1
      and not exists(select from detection_run dr where dr.detection_id=a.detection_id and (dr.parameters_snapshot->>'audit_only')::boolean)
      and not (i.audit->>'correction')::boolean))
    on conflict do nothing returning delivery_id""",
        to=RECIPIENT,
        preview=preview,
        live=preview is None,
    ).all()


def claim(c):
    return one(
        c,
        """with candidate as (select delivery_id from alert_delivery where
    (status='queued' or (status='failed' and next_retry_at<=now() and attempts<4)
      or (status='sending' and lease_until<now())) order by delivery_id for update skip locked limit 1)
    update alert_delivery d set status='sending',lease_until=now()+interval '60 seconds',
    attempts=attempts+1,next_retry_at=null from candidate where d.delivery_id=candidate.delivery_id returning d.*""",
    )


def capture(message):
    host = "mailpit" if os.getenv("DB_HOST") == "db" else "127.0.0.1"
    with smtplib.SMTP(host, 1025 if host == "mailpit" else 11025, timeout=6) as smtp:
        smtp.send_message(message)


def deliver(engine, send=capture):
    with engine.begin() as c:
        task = claim(c)
        if not task:
            return None
        e = one(
            c,
            """select v.*,s.recipient,b.summary_text,s.is_active and s.minimum_severity<=v.severity
        and v.observation_is_current and v.status='open' and r.is_active as eligible
        from v_anomaly_register v join anomaly_event a using(anomaly_id) join detection_rule r on r.rule_id=a.rule_id
        join alert_subscription s on s.subscription_id=:sid join ai_summary b on summary_id=:bid
        where v.anomaly_id=:id""",
            sid=task.subscription_id,
            bid=task.summary_id,
            id=task.anomaly_id,
        )
    status = "suppressed"
    error = "inactive or obsolete"
    retry = False
    mid = f"<sentinel-{engine.url.database}-{task.delivery_id}@example.invalid>"
    if task.attempts > 4:
        status = "failed"
        error = "expired lease • check for duplicates"
    elif e.eligible and e.recipient == RECIPIENT:
        message = EmailMessage()
        message["To"] = RECIPIENT
        message["From"] = "sentinel@example.invalid"
        message["Message-ID"] = mid
        body = json.loads(e.summary_text)
        message["Subject"] = "[TEST] " + body["headline"]
        message.set_content(
            "\n".join(
                [
                    f"Synthetic event {e.anomaly_id} · {e.detected_at}",
                    f"{number(e.actual)} vs {number(e.expected)} {e.unit} · change {number(e.change_pct)} %",
                    *[
                        f"Evidence {x['evidence_id']} · {x['text']}"
                        for x in body["measured_findings"]
                    ],
                    body["uncertainty"],
                    *body["recommended_checks"],
                ]
            )
        )
        try:
            send(message)
            status = "sent"
            error = None
        except (OSError, smtplib.SMTPException) as exc:
            status = "failed"
            error = type(exc).__name__
            retry = task.attempts < 4 and getattr(exc, "smtp_code", 400) < 500
    with engine.begin() as c:
        query(
            c,
            """update alert_delivery set status=:st,lease_until=null,last_error=:err,provider_message_id=:mid,
        sent_at=case when :sent then now() end,next_retry_at=case when :retry then now()+make_interval(secs=>:secs) end
        where delivery_id=:id and attempts=:n and status='sending'""",
            st=status,
            err=error,
            mid=mid,
            sent=status == "sent",
            retry=retry,
            secs=30 * 2 ** (task.attempts - 1),
            id=task.delivery_id,
            n=task.attempts,
        )
    return status
