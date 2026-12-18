# AI-Powered Business KPI Monitoring & Anomaly Intelligence System
## Engineering requirements, ERD and implementation guide

**Project owner:** Parth Gadekar  
**Document status:** Proposed v1 design — implementation and performance results are not yet verified.  
**Target roles:** Data Analyst, Business Analyst, BI Analyst, Data Quality Analyst, Operations Analyst, Business Systems Analyst and entry-level Data Engineer.  
**Working title for GitHub:** `kpi-anomaly-intelligence`  
**Companion files:** `KPI_Anomaly_Intelligence_ERD.png` (logical ERD) and `KPI_Anomaly_Intelligence_Schema.sql` (PostgreSQL starter migration).

## 1. Business problem and outcome

Organizations often monitor sales, revenue, returns and other business performance indicators through spreadsheets and manually reviewed dashboards. A static EDA notebook shows historical patterns but does not continuously identify statistically unusual events, explain the evidence, or alert responsible stakeholders.

Build a repeatable analytics system that ingests Excel/CSV data, validates inputs, calculates approved KPI definitions, detects departures from historical behavior, investigates contributing segments, generates evidence-grounded summaries and queues email alerts. An analyst should be able to trace every reported anomaly to a specific input file, metric series, observation revision, detection rule and run.

The application is a decision-support tool. It identifies deviations and potential contributing factors; it does not establish causation, autonomously change business processes, or guarantee that every anomaly is a real incident.

### Stakeholders

| Stakeholder | Need |
| --- | --- |
| Business analyst | Define KPI grain, rules, thresholds and reporting requirements; review the reason a metric changed. |
| Data analyst | Validate data, inspect time-series trends, compare segments, tune detection, investigate outliers. |
| Operations manager | Receive actionable alerts with magnitude, severity, timeframe, evidence and recommended checks. |
| BI analyst | Query consistent metric and anomaly views; create a dashboard with drill-downs. |
| Developer/data engineer | Maintain the pipeline, monitor failures, prevent duplicate processing, reproduce results. |

### MVP scope

- One retail or transactional business domain and one primary Excel/CSV source.
- Batch uploads and scheduled ingestion from a controlled folder.
- Daily KPI calculations; support overall and configured segment series (region/category/channel as available).
- Business thresholds, rolling Z-scores and IQR as explainable baseline techniques.
- A dashboard, anomaly investigation view, rule configuration, validation status, alert history and email preview/test mode.
- Optional LLM summarization using only validated metric values and evidence, plus deterministic fallback.
- Docker Compose, repeatable migrations, sample data, tests, documentation and reproducible screenshots.

Later: seasonal models, Isolation Forest, Slack/Teams, more data sources, dbt, Airflow, multi-user auth and deployment. Do not expand the MVP at the expense of a working end-to-end demo.

## 2. Recommended stack

| Layer | MVP tools | Reason |
| --- | --- | --- |
| Runtime | Python (choose a supported version shared by dependencies) | Data processing, detection, tests, integration |
| Ingestion | pandas, openpyxl, pathlib, SHA-256 with hashlib | Excel/CSV parsing, file discovery, deduplication |
| Validation | Pandera or Pydantic; pandas checks | Explicit schemas, row-level rejection, date/type/range rules |
| Database | PostgreSQL, SQLAlchemy 2.x, Alembic | Relational lineage, constraints, migrations and reporting |
| Analytics | pandas, NumPy; optional SciPy and scikit-learn | Rolling statistics, IQR, comparison; Isolation Forest as extension |
| API | FastAPI + Pydantic | Typed endpoints and testable business operations |
| Application | Streamlit + Plotly | Analyst-facing interactive dashboard and investigation |
| BI | Power BI Desktop, PostgreSQL connector | Dedicated portfolio BI report from read-only views; optional during MVP |
| Scheduling | APScheduler or OS cron, one worker | Daily batch execution; no need for heavyweight orchestrators |
| LLM | Provider adapter: configurable LLM API or local model | Grounded narrative only; deterministic fallback always available |
| Email | Python email/smtplib, Mailpit locally | Safe test delivery, SMTP provider only with explicit configuration |
| Infrastructure | Docker Compose, Git/GitHub, GitHub Actions | Local environment, tests and repeatability |
| Testing | pytest, PostgreSQL integration tests, Ruff | Validate data, calculations, API and idempotency |

Avoid unnecessary paid APIs. Free/open-source software does not make hosting or an external LLM/SMTP provider automatically free. Keep real sends and external model calls disabled by default; use Mailpit and a template in the demo. Pin dependencies after testing compatible versions. Never commit credentials, authentic production data or personal customer information.

## 3. System architecture and workflow

```mermaid
flowchart TD
  A[Excel / CSV input] --> B[Validate and fingerprint file]
  B --> C[Reject invalid rows and record run]
  B --> D[Compute validated KPI observations]
  D --> E[(PostgreSQL)]
  E --> F[Baseline and threshold detection]
  F --> G[Anomaly event and measured evidence]
  G --> H[Evidence-grounded summary or template]
  H --> I[Outbox / alert filters]
  I --> J[Mailpit / configured SMTP]
  E --> K[FastAPI and Streamlit]
  G --> K
  I --> K
  E --> L[Power BI read-only reporting]
  K --> M[Analyst review / status updates]
  M --> E
```

1. Discover or upload a permitted input. Store the original artifact in a controlled local data directory, compute its SHA-256 digest and record ingestion metadata. Do not execute macros or formulas from uploaded files.
2. Validate type, schema, natural row key, data freshness, date/time parsing, numeric ranges and expected category dimensions. Reject malformed rows; make the report visible. Halt publication if rules deem the file unsafe or incomplete.
3. Calculate approved KPIs at a consistent grain. Write new observations or immutable revised values inside a transaction. Keep exactly one current revision per series/period.
4. Select eligible periods, rule versions and historical observations strictly before the scored period. Run deterministic detection and log parameters, input fingerprints and results.
5. Persist anomaly snapshots (actual, expected, bounds, severity and history). Investigate available dimensions and store measured comparisons separately from hypotheses.
6. Generate a short explanation from structured evidence. Validate model output; use a template if unavailable or inconsistent.
7. Match active alert subscriptions to the metric and severity. Queue notifications transactionally; send with bounded retries. In test mode capture emails locally.
8. Update dashboards and allow the analyst to acknowledge, dismiss, resolve or reopen events. Store review timestamps and rationale.
9. Reconcile ingestion failures, missed periods, pending notifications and duplicate events; log errors without secrets.

## 4. Data requirements and demo

**Recommended starting dataset:** build a reproducible fictional retail dataset with a fixed random seed or select an openly licensed retail transaction dataset after checking its schema/license. If using fabricated data, label it synthetic in the README, dashboard and evaluation. Do not imply a real company's incident or a real business outcome.

Suggested layout: one row per unique transaction line; one file contains a complete day or complete explicitly identified date partition. Columns:

| Column | Type and validation |
| --- | --- |
| transaction_id | Text; not null, may repeat across lines |
| line_id | Text; not null; transaction_id + line_id unique |
| transaction_at | ISO datetime, interpret source timezone, normalize UTC |
| region/category/channel | Text or controlled enumeration; missing can be rejected or mapped to explicit Unknown |
| quantity | Integer >= 0 for this model; explicit return/cancellation flag |
| unit_price | Decimal >= 0 |
| discount_amount | Decimal >= 0, not above gross line revenue |
| status | completed / returned / cancelled; consistent transaction-level status |
| customer_id | Optional; pseudonymous or omitted; never send to LLM |

For MVP, use a complete batch per source/business date, not append-only daily delta files. Reject overlapping partial files unless an explicit reconciliation contract exists. A corrected complete partition creates new observation revisions only for changed values; retain original file and mappings. If raw rows later need querying, add a dedicated staging/fact table rather than mixing raw transactions with KPI observations.

### KPI catalog (daily, example currency USD)

| KPI | Definition | Typical concern |
| --- | --- | --- |
| Net sales | Completed line gross less discounts, with refunded lines subtracted according to documented return convention | Unusual increase/decrease; lower may be harmful |
| Orders | Count distinct completed transaction_id | Sudden decline |
| Average order value | Completed net sales excluding refunds / completed orders, undefined when denominator is zero | Unexpected movement |
| Return rate | Distinct returned transaction IDs / distinct eligible completed-or-returned IDs; percentage | Unusual increase |
| Units sold | Sum of quantity for completed lines | Sudden decline |
| Data quality rate | Valid rows / read rows; percentage with denominator check | Decline in quality |

Document metric definitions and return treatment before implementing, test hand-calculated examples, and use separate metric IDs for materially different definitions. Recompute ratios from numerators/denominators; do not average segment ratios or sum distinct-count KPIs. Do not add together overlapping segment hierarchies. Use exact decimal arithmetic where appropriate for currency. Store rates consistently as percentage points on a 0–100 scale and label units. Record source's business-day timezone; store period starts as UTC instants, use source calendar buckets across DST and consistent weekly alignment. Missing data is not zero: omit the undefined KPI observation, show the missing period as unavailable in the dashboard, and log an explicit quality/run exception separately from numerical anomalies.

## 5. Logical ERD

The companion PNG contains the full relational diagram with primary and foreign keys. The SQL file is the physical starter schema. The logical diagram omits duplicate lineage columns used by composite foreign keys in SQL.

```mermaid
erDiagram
  DATA_SOURCE ||--o{ INGESTION_RUN : receives
  INGESTION_RUN ||--o{ INGESTION_REJECT : rejects
  DATA_SOURCE ||--o{ METRIC : defines
  METRIC ||--o{ METRIC_SERIES : segments
  METRIC_SERIES ||--o{ KPI_OBSERVATION : contains
  INGESTION_RUN ||--o{ KPI_OBSERVATION : produces
  METRIC ||--o{ DETECTION_RULE : configures
  DETECTION_RULE ||--o{ DETECTION_RUN : executes
  METRIC_SERIES ||--o{ DETECTION_RUN : scans
  DETECTION_RUN ||--o{ ANOMALY_EVENT : discovers
  DETECTION_RULE ||--o{ ANOMALY_EVENT : identifies
  KPI_OBSERVATION ||--o{ ANOMALY_EVENT : triggers
  METRIC_SERIES ||--o{ ANOMALY_EVENT : locates
  ANOMALY_EVENT ||--o{ ANOMALY_EVIDENCE : supports
  ANOMALY_EVENT ||--o{ AI_SUMMARY : explains
  METRIC ||--o{ ALERT_SUBSCRIPTION : routes
  ANOMALY_EVENT ||--o{ ALERT_DELIVERY : queues
  ALERT_SUBSCRIPTION ||--o{ ALERT_DELIVERY : receives
  AI_SUMMARY |o--o{ ALERT_DELIVERY : optionally_includes
  ANOMALY_EVENT ||--o{ EVENT_REVIEW : receives
```

### Entity dictionary

| Entity | Purpose and grain | Key attributes and integrity |
| --- | --- | --- |
| data_source | One source configuration | source_id PK; name, source_type, timezone, cadence, schema_config, is_active |
| ingestion_run | One unique source + file hash, with retry on same run | ingestion_id PK; source_id FK; hash, location, status, counts, timestamps; unique source/hash |
| ingestion_reject | One validation rejection record | reject_id PK; ingestion_id FK; row number, error code, sanitized excerpt |
| metric | One approved KPI definition for one source | metric_id PK; source_id FK; unique source/code; units, aggregation, frequency, formula, business polarity |
| metric_series | One metric and canonical segment | series_id PK; metric_id FK; segment_key, JSON dimensions; unique metric/segment |
| kpi_observation | One calculated revision per series and period | observation_id PK; series and ingestion FKs; date/time, numeric value, sample_count, revision, is_current; unique series/time/revision; one current revision |
| detection_rule | One rule version per metric | rule_id PK; metric_id FK; method, JSON parameters, window, min_history, version; only one active version per rule name |
| detection_run | One series/rule/time window and input fingerprint | detection_id PK; rule/series FKs; params snapshot, algorithm version, status, counts; unique processing key |
| anomaly_event | One anomalous observation revision per rule version | anomaly_id PK; observation, detection, rule and series FKs; actual/expected/bounds/score/change, severity, status; unique observation/rule |
| anomaly_evidence | One measured comparison related to event | evidence_id PK; anomaly_id FK; factor, unit, actual, baseline, delta, method, source_ref |
| ai_summary | One model/prompt/input result for an event | summary_id PK; anomaly_id FK; provider/model, prompt version, input hash, text, validation status; deterministic fallback stored as a summary |
| alert_subscription | One authorized email recipient for a metric | subscription_id PK; metric_id FK; normalized recipient, minimum severity and active state |
| alert_delivery | One logical alert for an event and subscription | delivery_id PK; anomaly and subscription FKs; optional summary FK, state, attempts, lease, next retry, sent time, last error; unique event/subscription |
| event_review | One human action on an anomaly | review_id PK; anomaly_id FK; reviewer identity, action, note, reviewed_at |

Composite FKs in the schema enforce that observations belong to a series sourced by the correct import, detection runs pair rules/series of the same metric, anomaly events match the run/observation series and alert recipients subscribe to the same metric. A summary included in an alert must belong to the same event. Use restricted deletion (default NO ACTION) and explicit retention workflows; no blanket cascading deletes. Application transactions must enforce status transitions, correct aggregation, immutability of published revisions/rule versions, rejection policy and sanitized error payloads.

### Reporting model

The operational ERD is normalized for lineage and reliable processing. For Power BI, create a separate star-shaped reporting layer from the provided `v_current_kpi` and `v_anomaly_register` views:

- FactKPI (one current metric series/period), FactAnomaly (one anomaly event), optionally FactIngestion and FactDelivery.
- DimDate, DimMetric and DimSeries/Segment, with one-to-many single-direction relationships from dimensions to facts.
- Join by date, metric_id and series_id using a consistent model grain; avoid fact-to-fact joins. Review historical anomalies separately from active observation revisions; label superseded observations.
- Import mode for the demo, with a documented refresh procedure. Real deployments require their own security, credentials and refresh design.

## 6. Anomaly detection design

### Candidate methods

| Technique | MVP usage and limitations |
| --- | --- |
| Business threshold | Explicit min/max bounds for metrics with business rules. Explainable; may cause repetitive alerts if limits are poorly calibrated. |
| Rolling Z-score | Compare current x with previous W valid completed periods. z = (x − mean) / sample std. Candidate alert when abs(z) >= configured threshold (start with 3). Requires enough history, nonzero standard deviation and reasonably stable distribution. |
| Rolling IQR | Prior Q1, Q3; IQR = Q3 − Q1. Flag x outside Q1 − 1.5×IQR or Q3 + 1.5×IQR. More resistant to isolated extreme points; zero IQR needs explicit fallback. |
| Seasonal comparator (stretch) | Median or mean of preceding same-weekday periods rather than mixed days; compare with a fixed window. Useful in retail weekly cycles. |
| Isolation Forest (stretch) | Multivariate anomaly score from normalized, lagged KPI features. Train without future data; record model/training version and contamination setting. Do not present output as causal explanation. |

MVP default: one active rule per metric for alerting; additional rules may run in shadow/evaluation mode (never send shadow alerts). The `parameters` configuration stores window, threshold(s), severity bands, allowed direction, minimum sample count, and `alert_enabled`. Begin with a 28-period rolling window and at least 14 valid prior observations; these are proposed defaults, not universal statistical guarantees. Validate thresholds against representative data, seasonality, false positives and incident cost. Score one observation per period strictly against data available before that period; no centered rolling windows, future leakage or look-ahead when backtesting. Store the actual historical observation revision IDs and hashes in the run parameters_snapshot JSON or a versioned audit artifact referenced there, together with the input fingerprint, for reproducibility. A run's evaluation window is [start, end).

### Severity and evidence policy

- Severity 1 (low), 2 (medium), 3 (high) derived from configurable absolute deviation, relative deviation or rule score. A configurable initial Z-score mapping: 3–<4 low, 4–<5 medium, >=5 high. A threshold rule needs metric-specific bands; do not apply the Z-score bands blindly.
- Direction records above/below expected and business polarity describes whether it is adverse. A rising sales metric may be notable but not automatically harmful; configure actionability.
- Expected = historical mean, median or configured reference as appropriate; persist bounds and actual. Percentage change = 100 × (actual − expected) / abs(expected), otherwise null when expected is zero or undefined. Display null as N/A, not infinity.
- If std or IQR is zero, use explicitly configured absolute deviation/business threshold or skip statistical scoring and log reason; never divide by zero. Insufficient history, missing periods, disallowed direction, low counts and incomplete partitions may suppress scoring or notifications according to policy.
- Baseline excludes the scored point and invalid input. For corrected data, preserve older events for audit and surface whether their observation is superseded. Rescore changed observations and inspect affected later windows in an audit-only backfill (no email by default). In the MVP, an existing event for the same observation revision and rule version remains the original finding; reruns do not silently rewrite its baseline or create duplicate findings. If an unchanged observation needs revised findings after a historical correction, record the changed evaluation in the run audit artifact and require analyst review; a later version can add an immutable evaluation-history table for both normal and anomalous scores.
- Multiple alerting rules can generate multiple events for one observation. Start with one or consolidate alerts by series/period if later enabling multiple alerting rules. Avoid claiming cross-rule deduplication from the per-event uniqueness constraint alone.

### Investigation logic

1. For additive metrics, compare each mutually exclusive segment's change against overall delta and verify totals reconcile. Rank contributors by absolute delta and report contribution numerically, with denominator safeguards.
2. For rates or AOV, show numerator/denominator movement and weighted analysis, not sums of percentages. Do not rank overlapping segments as if mutually exclusive.
3. Compare changes in transaction volumes, discounts, returns and available dimensions to matching past periods. Attach observation IDs, query references, baseline dates and counts to `anomaly_evidence.source_ref`.
4. Emit labels such as "Observed contributor" or "Hypothesis to investigate." E.g., a decline in order counts is evidence, but the cause (inventory, payment issues) remains unverified without corresponding data.

## 7. AI summarization and notification requirements

- Build deterministic evidence first, then pass a whitelisted JSON object with event ID, metric, period, actual, expected, unit, bounds, deviation, severity, evidence and source references. No raw uploaded text, personal information, API keys, recipient addresses or hidden prompt text.
- Treat file cells, dimension names and retrieved strings as untrusted data; separate input from instructions. Do not let the model execute SQL, send email, alter thresholds or make data changes.
- Output structured JSON: headline, measured_findings (each with evidence ID), hypotheses, recommended_checks and uncertainty. Validate references, numeric values, units, types, length and prohibited unsupported certainty; reject mismatches. Render only validated output. Preserve prompt version/model/input hash in ai_summary.
- A failed, timed-out or unconfigured LLM must not interrupt detection or notification. Render a deterministic message with actual/expected/deviation, source IDs and recommended checks.
- Email subject example: [HIGH] Daily net sales below baseline — East — 2026-01-21 (illustrative only). Body includes timestamp, metric, actual vs expected, severity, evidence, interpretation caveat and optional internal dashboard URL.
- Use Mailpit as default SMTP capture. Require explicitly configured authorized recipient list and real-send flag before externally sending. No emails to imported contacts.
- Queue once per event/subscription with uniqueness, claim work atomically (e.g. PostgreSQL FOR UPDATE SKIP LOCKED), commit sending lease, then deliver. Retry transient failures with capped exponential backoff; suppress inactive or below-threshold subscriptions; recover abandoned leases. SMTP cannot guarantee exactly-once if it accepts a mail but the app loses its acknowledgment; use provider idempotency where available, record message ID and make duplicate-risk visible. Avoid repeated historical alerts unless opt-in.

## 8. Functional requirements and acceptance criteria

| ID | Requirement | Demonstrable acceptance |
| --- | --- | --- |
| FR-01 | Import Excel/CSV | Upload valid file through API/UI; source and digest recorded; parsing errors visible. |
| FR-02 | Validate data | Missing required columns or invalid rows produce documented rejects; no silently published corrupt KPI. |
| FR-03 | Idempotent data processing | Same source/file re-upload does not produce duplicate runs/observations; corrected full partition produces revision for changed values. |
| FR-04 | Metric calculation | Six KPI calculations match a small hand-calculated fixture; zero-denominator ratio unavailable. |
| FR-05 | Statistical detection | Known injected spike/drop produces correct event under configured rule; ordinary observations do not all flag; missing history is handled. |
| FR-06 | Traceability | Open event and navigate to source run, observation revision, rule version, run and evidence; same inputs reproduce calculations. |
| FR-07 | Explainability | Measured findings match stored evidence with counts/units; absent evidence explicitly acknowledged. |
| FR-08 | AI fallback | Simulated model timeout or invalid JSON triggers template; no imaginary facts in visible summary. |
| FR-09 | Alert workflow | Eligible test alert captured in Mailpit, low severity suppressed, retry and duplicate behavior observable. |
| FR-10 | Review lifecycle | Analyst acknowledges/resolves/dismisses/reopens; status and history remain consistent in one transaction. |
| FR-11 | Dashboard | Filter by date, metric, segment, severity, status; detail shows trend/expected band and evidence; ingestion freshness and failed runs visible. |
| FR-12 | BI integration | Read-only reporting views return matching totals and anomaly counts; Power BI report documented if built. |
| FR-13 | Scheduled runs | Trigger same pipeline manually or daily; overlap blocked, restart safe, run status recorded. |
| FR-14 | Configuration | Rule/threshold change creates version; earlier anomalies retain the actual version; default recipients and settings are safe. |

Non-functional requirements: local-first reproducible setup; least-privilege DB roles; no secrets in git/logs/UI; validate extension, file size and content; disable spreadsheet macro execution; configure log redaction; read-only BI access; parameterized DB queries; restricted file paths; dependency scanning; timezone consistency; auditability; accessible chart legends, labels and no severity-by-color-only; documented limitations.

## 9. User interface and API

Dashboard pages:

1. **Overview:** current KPI cards with period/context, expected vs actual line chart with anomaly markers, counts by status/severity, freshness and filter controls.
2. **Anomaly register:** sortable table with period, metric, segment, deviation, severity, status; open detail.
3. **Investigation:** baseline bounds, raw/current revision, comparable periods, segment contributions, measured findings and recommended checks, evidence references and review actions.
4. **Ingestion & rule configuration:** file upload and validation/reject report; latest run; current thresholds with rule history; notification test mode.
5. **Delivery history:** queued/sent/failed/suppressed and retry status.

Proposed FastAPI endpoints (version /api/v1):

| Method/path | Function |
| --- | --- |
| POST /sources/{source_id}/imports | Upload validated file envelope, return run identifier/status |
| GET /imports/{ingestion_id} | Run counts, sanitized validation details |
| GET /metrics | Metric definitions and series filters |
| GET /series/{series_id}/observations?start=&end= | Paginated time series; default to current revisions |
| GET /anomalies | Filtered, paginated anomaly list |
| GET /anomalies/{anomaly_id} | Event, observation provenance, rules, evidence, validated summary, reviews |
| POST /anomalies/{anomaly_id}/reviews | Append authorized action and update current status |
| POST /metrics/{metric_id}/rules | Create versioned rule; validate parameters |
| POST /runs/detection | Trigger eligible detection run; prevent duplicates |
| GET /deliveries | Status and retry history, mask recipient |
| GET /health | Service readiness and DB connectivity |

MVP runs locally and is not exposed to public networks. Before public deployment, require authentication, authorization, per-user roles, TLS, upload rate limits, audit identity and secure configuration. For local UI, use a documented analyst identity and enforce allowed state transitions.

## 10. Repository and implementation order

```text
kpi-anomaly-intelligence/
  README.md
  AGENTS.md
  pyproject.toml
  .env.example
  .gitignore
  docker-compose.yml
  Dockerfile
  migrations/
  docs/                 # ERD, KPI catalog, architecture, evaluation, screenshots
  data/sample/          # approved public or synthetic fixture, license/generator
  scripts/              # seed, sample generator, manual run
  src/kpi_intelligence/
    config.py
    db/                 # ORM models + repository operations
    ingestion/          # Excel/CSV adapter, validations, run audit
    metrics/            # pure functions and segment aggregation
    detection/          # rule registry, rolling + IQR + threshold
    evidence/           # comparisons, source references
    summarization/      # structured LLM adapter + template fallback
    notifications/      # outbox, SMTP adapter, retry worker
    orchestration/      # scheduler, run lifecycle
    api/                # FastAPI routers, request/response models
    dashboard/          # Streamlit pages, charts and filters
  tests/
    unit/
    integration/
    fixtures/
  .github/workflows/ci.yml
```

### Build phases (suggested 5–7 days for an MVP with an AI coding agent; no guarantee)

| Phase | Output and exit condition |
| --- | --- |
| 1. Foundations (day 1) | Repo, environment, local Compose DB/Mailpit, migration, ERD, approved input contract and deterministic fixture. Schema applied successfully in scratch DB. |
| 2. Data pipeline (day 2) | Import dedupe, validation reports, partition reconciliation, KPI aggregation, lineage and tests. Hand-calculated fixture verified. |
| 3. Detection (day 3) | Rolling Z, IQR, threshold rules, no-leakage windows, event idempotency, calibrated sample and logged runs. |
| 4. Evidence & summary (day 4) | Contributor analysis, structured AI adapter, validation and template fallback; audited review lifecycle. |
| 5. Alerts & dashboard (day 5) | Transactional queue, Mailpit demo, interactive dashboard and FastAPI. |
| 6. QA & BI (days 6–7) | CI, SQL/BI views, Power BI report if feasible, reproducible README, demo screenshots, benchmark and limitations. |

If limited to three days, complete phases 1–3, deterministic summary, basic Streamlit and Mailpit. Add API depth, external LLM and Power BI after core correctness. Do not add Airflow/Kafka/Kubernetes purely for keywords.

## 11. Testing and evaluation plan

**Unit tests:** KPI arithmetic, duplicate keys, missing fields, invalid dates, discount bounds, return convention, zero denominator, timezone/DST, invalid rule parameters, insufficient history, constant baseline, Z-score/IQR boundary, severity, directional suppression, all summary validation checks.

**Database integration tests:** migration fresh install, constraints and composite lineage, current revision uniqueness, concurrent imports, dedupe, transaction rollback, rule version changes, anomaly unique event, event/summary match, event/subscription match, reviewer status update, outbox claim and retry. Test against PostgreSQL, not just SQLite, because types/partial indexes differ.

**End-to-end scenario:** seeded daily data → import → validate → aggregate → injected anomaly → baseline → evidence → validated/template summary → one logical queued alert → Mailpit capture → dashboard drill-down → acknowledge → rerun without duplicate logical event or delivery.

**Evaluation:** Use chronological split (calibrate on earlier data, test later). Generate distinct labeled synthetic spikes, dips, both gradual drift and false alarm checks using fixed seeds; keep labels outside model inputs. Compare rule methods on same periods and eligible observations. Report precision, recall, F1, false alerts per 100 scored observations, detection delay, and runtime/volume; distinguish injected events from real events and missing history. Do not claim accuracy or efficiency before measuring. Real public data may lack incident labels; present qualitative checks separately.

**Operational tests:** process startup/restart, stale/failed import, partial file, repeated scheduled job, malformed XLSX, oversized file, provider failure, abandoned SMTP lease, real-send default off, secrets scan. Set explicit performance targets after dataset size is known, and report measured throughput and hardware rather than fabricated percentages.

## 12. Environment and safety

Proposed environment variables (sample names only; secret values never stored):
- DATABASE_URL, APP_TIMEZONE, DATA_DIR, MAX_UPLOAD_MB, LOG_LEVEL
- LLM_ENABLED=false, LLM_PROVIDER, LLM_MODEL, LLM_API_KEY
- SMTP_HOST=mailpit, SMTP_PORT=1025, SMTP_USER, SMTP_PASSWORD, EMAIL_REAL_SEND=false
- ALERT_MAX_ATTEMPTS, SCHEDULE_ENABLED=false, SCHEDULE_TIME

Local Compose services: database, API/app, Mailpit; optionally a single scheduler/notification worker. Bind admin/test interfaces to loopback. Use exact tested package versions; provide documented commands for migration, seed, manual run, API startup, Streamlit startup and test suite. Never start processing an existing database or mailing real recipients without explicit approval.

## 13. Instructions to the Codex agent

Treat this specification and its companion logical ERD and SQL as the initial contract. Work in a new repository or an explicitly designated existing project; inspect it before writing. Do not overwrite unrelated code. Use Python, PostgreSQL and Streamlit; preserve the MVP scope. Before adding packages, confirm current official docs and compatible versions. Explain decisions that change the data model or business definitions, and document them.

- Start by writing/update AGENTS.md, KPI dictionary, implementation plan and acceptance checklist. Review the SQL with migrations; do not deploy to production. Run migration in a disposable development database, then test every FK/unique constraint and reporting view.
- Implement in phases, prioritizing data integrity over UI polish. Prefer simple modules, pure analytics functions, type hints, structured logs and tests. Avoid broad abstractions and unnecessary frameworks. Commit logical milestones only if requested.
- Use configuration and fixtures, never hardcoded credentials. Keep LLM and real email disabled in local demo. Do not install unreviewed packages or access real email/credentials without approval.
- Avoid future leakage or invented causes. Write deterministic fallbacks; make missing data explicit. Retain source, ingestion, observation revision, rule version and input snapshots.
- At the end of each phase, run appropriate tests and record actual results/failures. Keep acceptance checklist current. Make final review reproducible with clear run commands and a small example.
- Deliver a working repo, ERD, migration files, seeded demo, test results, API docs, screenshots, evaluation report and truthful portfolio bullets based on measured results. Do not fake dashboard metrics, accuracy, data provenance, or test passes.

## 14. Definition of done

- [ ] PostgreSQL migration succeeds in fresh local DB; constraints and views verified.
- [ ] Input contract and demo data source documented; license or synthetic status clear.
- [ ] Hand-verified KPI fixture and no-leak detection tests pass.
- [ ] Re-upload, revisions, reruns and alert queue deduplication tested.
- [ ] End-to-end demonstration reaches Mailpit in test mode without real mail.
- [ ] Dashboard shows filters, trend and baseline, anomaly details and traceable evidence.
- [ ] LLM fallback and validated-summary path tested; no false causal claims.
- [ ] Review lifecycle audited; errors/freshness visible.
- [ ] BI views validated; Power BI report and screenshots if implemented.
- [ ] CI/test report and reproducible README complete; evaluation results actually measured.
- [ ] All secrets omitted; scope and limitations disclosed in README.

**Portfolio positioning:** Present it as a functional business monitoring and anomaly investigation system with an explainable statistical core, relational lineage, visual reporting and safe alerting. Use actual dataset size, tested metric coverage, measured precision/recall or run time only after implementation and evaluation.
