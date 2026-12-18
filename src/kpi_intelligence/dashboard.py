import os
from datetime import date, timedelta

import httpx
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

st.set_page_config(page_title="Sentinel | Retail intelligence", page_icon="◈", layout="wide")
st.markdown(
    """<style>
[data-testid=stMainBlockContainer]{padding-top:3rem;max-width:1500px}
[data-testid=stMetric]{background:white;border:1px solid #dbe4e9;padding:14px;border-radius:12px}
[data-testid=stMetricValue]{font-size:1.65rem;font-weight:600}
h1,h2,h3{letter-spacing:-.035em}
</style>""",
    unsafe_allow_html=True,
)
api = httpx.Client(
    base_url=os.getenv("API_URL", "http://127.0.0.1:18080") + "/api/v1/",
    timeout=120,
    trust_env=False,
)


def call(path, method="GET", **kw):
    try:
        resp = api.request(method, path, **kw)
        resp.raise_for_status()
        return resp.json()
    except httpx.HTTPError:
        st.error("Request failed. Check API availability, input and allowed transitions.")
        st.stop()


def fmt(v):
    return "N/A" if v is None else f"{float(v):,.2f}"


def day(x):
    return x["period_start"][:10]


with st.sidebar:
    st.subheader("◈  Sentinel")
    st.caption("RETAIL INTELLIGENCE   /   V1")
    page = st.radio(
        "Workspace",
        ["Overview", "Anomaly register", "Investigation", "Imports & rules", "Deliveries"],
        label_visibility="collapsed",
    )
    st.divider()
imports = call("imports")
days = [date.fromisoformat(r["day"]) for r in imports if r["status"] == "succeeded"]
if not days and page != "Imports & rules":
    st.info("Start with Imports & rules.")
    st.stop()
metrics = call("metrics")
st.caption("SYNTHETIC RETAIL   /   DAILY   /   NEW YORK   ·   MAILPIT ONLY")
if page == "Imports & rules":
    st.title(page)
    with st.form("upload"):
        file = st.file_uploader("Daily snapshot · maximum 5 MB", type=["csv", "xlsx"])
        a, b = st.columns(2)
        d = a.date_input("Business date", date.today() - timedelta(days=1))
        n = b.number_input("Declared lines", 1, 50000, 20)
        full = st.checkbox("I confirm this is a complete partition")
        correct = st.checkbox("Authorize correction of this day")
        if st.form_submit_button("Validate and import") and file and full:
            result = call(
                "sources/1/imports",
                "POST",
                params={"day": str(d), "count": n, "complete": True, "correct": correct},
                files={"file": (file.name, file.getvalue())},
            )
            st.session_state["last"] = result["ingestion_id"]
            st.rerun()
    if "last" in st.session_state:
        log = call(f"imports/{st.session_state['last']}")
        st.write(
            f"Import {log['ingestion_id']} · {log['status']} · {log['rows_rejected']} rejected"
        )
        if log["rejects"]:
            st.dataframe(log["rejects"][:100])
    if st.button("Run detection and prepare alerts"):
        st.write(call("runs/detection", "POST"))
    st.dataframe(imports, hide_index=True, height=220)
    if imports:
        rid = st.selectbox("Inspect run", [r["ingestion_id"] for r in imports])
        st.json(call(f"imports/{rid}"), expanded=False)
    st.subheader("Rule history")
    rules = call("rules")
    st.dataframe(rules, hide_index=True)
    if metrics:
        names = {m["metric_id"]: m["name"] for m in metrics}
        mid = st.selectbox("Metric", names, format_func=names.get)
        current = next((r["parameters"] for r in rules if r["metric_id"] == mid), {})
        import json

        config = st.text_area(
            "Versioned parameters · IQR cutoff 1.5 recommended · threshold bands in metric units",
            json.dumps(current, indent=2),
            height=240,
            key=f"rule{mid}",
        )
        if st.button("Publish new version"):
            try:
                call(f"metrics/{mid}/rules", "POST", json=json.loads(config))
                st.rerun()
            except ValueError:
                st.error("Invalid JSON")
    st.stop()
if page == "Deliveries":
    st.title("Delivery history")
    st.caption(
        "Local capture only · Retries may duplicate SMTP messages after lost acknowledgments."
    )
    if st.button("Process next eligible delivery"):
        st.write(call("deliveries/process", "POST"))
    st.dataframe(call("deliveries"), hide_index=True)
    st.stop()

with st.sidebar:
    span = st.date_input("Business dates", (min(days), max(days)))
    if len(span) != 2:
        st.stop()
    names = {m["code"]: m["name"] for m in metrics}
    code = st.selectbox("Metric", names, format_func=names.get)
    segment = st.selectbox("Region", ["Overall", "East", "West"])
    level = st.selectbox(
        "Severity",
        [0, 1, 2, 3],
        format_func=lambda x: ["All levels", "1 · Low", "2 · Medium", "3 · High"][x],
    )
    status = st.selectbox(
        "Event status",
        ["", "open", "acknowledged", "resolved", "dismissed"],
        format_func=lambda x: x.title() or "All statuses",
    )
    st.caption(
        f"Latest batch · {max(days)}  \n{(date.today() - max(days)).days} days old · {sum(r['status'] == 'failed' for r in imports)} failed runs in recent history"
    )
params = {"start": str(span[0]), "end": str(span[1]), "limit": 2000}
events = call(
    "anomalies", params=dict(**params, metric=code, segment=segment, severity=level, status=status)
)
by_id = {e["anomaly_id"]: e for e in events}


def investigate():
    if not events:
        st.info("No matching events.")
        return
    options = list(by_id)
    aid = st.selectbox(
        "Event",
        options,
        format_func=lambda i: (
            f"#{i}   ·   {day(by_id[i])}   ·   {by_id[i]['status']}   ·   severity {by_id[i]['severity']}"
        ),
    )
    e = call(f"anomalies/{aid}")
    st.subheader(f"{e['metric_name']} · {e['segment_key']} · {day(e)}")
    if not e["observation_is_current"]:
        st.warning("Superseded observation")
    for col, key in zip(st.columns(4), ["actual", "expected", "lower_bound", "upper_bound"]):
        col.metric(key.replace("_", " ").title() + " · " + e["unit"], fmt(e[key]))
    st.caption(
        f"Revision {e['revision']} · Rule {e['rule_id']} v{e['rule_version']} · Detection {e['detection_id']} · Import {e['ingestion_id']} · {e['validation_status']}"
    )
    history = e["parameters_snapshot"]["history"]
    st.caption(
        f"{len(history)} prior observations · Change {fmt(e['change_pct'])}% · {e['method']}"
    )
    grouped = [r for r in e["evidence"] if r["method"] == "region vs prior mean"]
    if grouped:
        total = sum(r["delta"] for r in grouped)
        st.dataframe(
            [
                {
                    "Region": r["factor"],
                    "Actual": fmt(r["actual"]),
                    "Prior mean": fmt(r["baseline"]),
                    "Delta": fmt(r["delta"]),
                    "Share of net change": f"{r['delta'] / total:.1%}"
                    if abs(total) > 1e-7
                    else "N/A",
                }
                for r in grouped
            ],
            hide_index=True,
            width="stretch",
        )
    summary = e["summary"]
    for f in summary.get("measured_findings", []):
        st.write(f"**E{f['evidence_id']}**  {f['text']}")
    if not e["evidence"]:
        st.info("No evidence available.")
    st.caption(summary.get("uncertainty", ""))
    st.info(" ".join(summary.get("recommended_checks", [])) or "No checks available.")
    with st.expander("Source files, comparable days and observation IDs"):
        st.json(e)
    if e["reviews"]:
        st.dataframe(e["reviews"], hide_index=True)
    actions = {
        "open": ["acknowledged", "dismissed", "resolved"],
        "acknowledged": ["resolved", "dismissed"],
        "resolved": ["reopened"],
        "dismissed": ["reopened"],
    }
    with st.form("review"):
        action = st.selectbox("Review as local-analyst", actions[e["status"]])
        note = st.text_input("Rationale", max_chars=500)
        if st.form_submit_button("Save review"):
            call(f"anomalies/{aid}/reviews", "POST", json={"action": action, "note": note})
            st.rerun()
    if st.button("Queue test preview in Mailpit"):
        st.write(call(f"anomalies/{aid}/preview", "POST"))


if page == "Investigation":
    st.title(page)
    investigate()
    st.stop()
if page == "Anomaly register":
    st.title(page)
    st.dataframe(
        [
            {
                k: e[k]
                for k in [
                    "anomaly_id",
                    "period_start",
                    "code",
                    "segment_key",
                    "actual",
                    "expected",
                    "change_pct",
                    "severity",
                    "status",
                    "observation_is_current",
                ]
            }
            for e in events
        ],
        hide_index=True,
    )
    investigate()
    st.stop()
st.title("Performance overview")
st.caption(
    f"{segment}   /   {span[0]:%d %b %Y} – {span[1]:%d %b %Y}   ·   Cards show the final selected day"
)
series = {m["code"]: m for m in metrics if m["segment_key"] == segment}
current = []
for col, (k, m) in zip(st.columns(6), series.items()):
    data = call(f"series/{m['series_id']}/observations", params=params)
    if k == code:
        current = data
    val = data[-1]["value"] if data and day(data[-1]) == str(span[1]) else None
    unit = m["unit"]
    label = (
        "N/A"
        if val is None
        else ("$" + fmt(val) if unit == "USD" else fmt(val) + "%" if unit == "%" else str(int(val)))
    )
    col.metric(m["name"].replace("Average order value", "Avg. order"), label)
st.subheader(names[code] + " · " + series[code]["unit"])
if current:
    frame = pd.DataFrame(current)
    frame.index = pd.to_datetime(frame.period_start.str[:10])
    frame = frame.reindex(pd.date_range(*span))
    fig = go.Figure()
    for field, label, color in [
        ("lower_bound", "Lower", "#afd5cf"),
        ("upper_bound", "Expected range", "#afd5cf"),
        ("expected", "Expected", "#0a816e"),
        ("value", "Actual", "#194693"),
    ]:
        fig.add_scatter(
            x=frame.index,
            y=pd.to_numeric(frame[field]),
            name=label,
            mode="lines",
            line={
                "color": color,
                "width": 2.6 if field == "value" else 1.5,
                "dash": "dash" if field == "expected" else "solid",
            },
            fill="tonexty" if field == "upper_bound" else None,
            fillcolor="rgba(20,150,130,.11)",
            showlegend=field != "lower_bound",
        )
    active = [e for e in events if e["observation_is_current"]]
    fig.add_scatter(
        x=[day(e) for e in active],
        y=[e["actual"] for e in active],
        mode="markers",
        name="Anomaly",
        marker={"symbol": "diamond", "size": 11, "color": "#c44c24"},
    )
    fig.update_layout(
        height=335,
        margin={"l": 0, "r": 8, "t": 5, "b": 0},
        legend={"orientation": "h"},
        hovermode="x unified",
    )
    st.plotly_chart(fig, width="stretch")
else:
    st.info("Unavailable for this period")
st.subheader(f"{len(events)} matching events")
if events:
    st.caption(
        "  ·  ".join(
            f"{v} {k}" for k, v in pd.Series([e["status"] for e in events]).value_counts().items()
        )
        + "  /  "
        + "  ·  ".join(
            f"{sum(e['severity'] == i for e in events)} {n}"
            for i, n in enumerate(["low", "medium", "high"], 1)
        )
    )
    st.dataframe(
        [
            {
                "Event": e["anomaly_id"],
                "Date": day(e),
                "Actual": fmt(e["actual"]),
                "Expected": fmt(e["expected"]),
                "Severity": e["severity"],
                "Status": e["status"],
                "Current": e["observation_is_current"],
            }
            for e in events
        ],
        hide_index=True,
        width="stretch",
    )
