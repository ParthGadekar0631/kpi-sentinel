# Operating notes

## Data and audit
Use only a new dedicated Compose volume. Alembic 001 loads the original SQL without its transaction wrapper and grants local roles. Migration 002 appends ingestion_run.audit JSONB for the declared day and count, key fingerprint, omitted values, components and observation mapping. No extra business entities. The ERD shows the logical model. SQLAlchemy Core uses bound parameters. The API has no administrative role in Compose. The workstation running migrations holds all three local credentials.

The CSV source also accepts XLSX as a transport. Controlled files are stored under data/private/sentinel by digest. A rejected batch publishes nothing. The same digest returns its successful run or retries a failed run. Reject rows include earlier attempts. Changing values or sample population size creates a revision. Missing ratios retire current points. Use a new complete snapshot with identical line keys to correct a day. To validate an original file, compare Get-FileHash -Algorithm SHA256 with the import's file_hash. Archive private storage and PostgreSQL together. Local artifacts have no automated deletion.

## Detection
Every run evaluates one local business day [midnight, next midnight). Up to 28 calendar days precede the point. Missing days have no weight. Z uses sample SD and an inclusive absolute cutoff of 3, medium 4 and high 5. IQR uses linear quartiles and strict fences, with score measured in IQR units outside the nearer quartile. Set cutoff 1.5 explicitly for IQR. Thresholds use strict bounds, with the breached boundary as reference and severity measured by distance in metric units. Use lower and/or upper and set meaningful medium/high distances. Minimum history 14 applies only to statistical rules. Zero spread skips scoring. Sales, orders, AOV, units and quality prefer increases. Only return rate prefers decreases. Choose direction below or above to restrict findings. Notification eligibility is independent of polarity.

Recomputing changed windows creates new audit snapshots. An existing observation/rule event keeps its first baseline. Compare later detection_run.parameters_snapshot values before acting. A historical rule version remains available in the register. The overview band uses the latest active rule and can differ from a marker's original rule. The original bounds are in Investigation. Corrections use event-time history and reflect updated facts. They are not a reconstruction of arrival-time knowledge. The backtest uses generated chronological values without late arrivals.

## Local worker
Place daily files and matching manifests in data/private/incoming. Write the data file first and atomically publish its matching JSON last. Example for batch.csv with twenty lines

```json
{"day":"2025-04-01","count":20,"complete":true,"format":"csv"}
```

Use the UI for corrections. Run manually with the command in README or start docker compose --profile scheduled up -d scheduler after seeding. One worker scans at 06:00 New York and drains every 15 seconds. A transaction lock skips overlapping pipelines. A failed transaction leaves the batch ready for another scan. A malformed manifest blocks that scan, so fix it before retrying. Check data/private/pipeline.jsonl, the import screen and docker compose logs scheduler. Stop with docker compose stop scheduler. The manual trigger includes folder discovery and detection. No automated catch-up while the host is down. Use a manual run after outages.

Only sales has a default subscription. Severity 2 or 3 is eligible. Automatic alerts target yesterday, excluding corrections and repeat window evaluations. Test preview can queue an older open event. Only Mailpit and analyst@example.invalid are supported. One logical delivery per subscription/event. Failed transient attempts back off 30, 60 and 120 seconds. A 60-second expired lease can be reclaimed. A lost SMTP acknowledgment can produce a duplicate with the same Message-ID. Inspect Mailpit before retrying. A preview processes the oldest eligible queue entry.

## Limitations
Local analyst identity only. No Internet exposure, external delivery, payment integration or production authentication. Bindings are loopback on the host. Use trusted synthetic files only. The 5 MiB file check occurs after multipart parsing. XLSX has a 20 MiB expansion cap and formulas are rejected. The UI uses recent imports (200), up to 2,000 filtered points/events and 500 deliveries. Use API pagination for longer series. Quality in published complete files is always 100%. Inspect rejection counts for bad files. No independent upstream completeness proof, automated tuning, multitenancy or live incident labels. Detection scans current history in memory. Performance at production volume is unknown.

LLM_ENABLED defaults off. A host process may opt in to an already installed loopback Ollama llama3.2 model. The adapter can select approved checks and reorder evidence. Its constrained JSON must match the whitelist. Raw inputs and recipients are excluded. Failures produce a stored fallback. Existing summaries are retained. No external provider was enabled.
