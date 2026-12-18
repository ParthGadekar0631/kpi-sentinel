# Implementation plan and validation log
1. Foundation • migration, ERD, fixture, services
2. Pipeline • FR01–04
3. Detection • FR05–06,14
4. Evidence and reviews • FR07–08,10
5. Alerts, scheduling and UI • FR09,11,13
6. BI and QA • FR12, evaluation, CI and demo
See contract sections 8 and 14 for individual exit criteria.

Phase 1 passed. Clean Alembic install and replay. 1 schema test passed after fixing inline UNIQUE count and percent escaping. 14 PK, 19 FK, 20 unique constraints validated in catalog. Phase 2 migration adds ingestion_run.audit for complete partition mapping, components and omissions.

Phase 2 passed. 3 cumulative tests including CSV/XLSX, DST, invalid rows, two simultaneous imports, partial corrections, changed-only revisions and all six fixture values.

Phase 3 passed. 5 cumulative tests. Prior-only snapshots, injected volume jump, repeat detection, rule version preservation and statistical boundaries. Synthetic demo seeded with 60 days.

Phase 4 passed. 2 targeted tests for constrained output, timeout, weighted and regional evidence and review transitions. 12 initial demo events.

Phase 5 passed. API and schedule tests passed including lock contention, Mailpit capture, suppression, retry and expired lease. Edge screenshots recorded. Ruff initially flagged style and exception handling. Cleaned up and reran.

Phase 6 passed locally. PostgreSQL rejected references from temporary tables to permanent ones in our first test harness. Switched to isolated copies rolled back at transaction end. All 19 FK and 20 unique definitions rejected violations individually. Both partial unique indexes rejected duplicates on the original tables. Final suite 11 passed with one Starlette test-client deprecation warning. Ruff lint and format passed. pip-audit reported no known vulnerabilities for the exported local runtime set at scan time. No generated local passwords matched the scanned project text files.

## Acceptance evidence
- [x] FR01–04 · test_pipeline and test_api cover hand arithmetic, CSV, XLSX, DST, bad schema, rollback, concurrent deduplication, revisions and missing ratios.
- [x] FR05–06 and FR14 · test_detection and scripts/verify.py cover no leakage, historical corrections, version preservation and replay of 1,080 snapshots including skips.
- [x] FR07–08 and FR10 · test_evidence covers contributors, pooling, constrained output with a model double, timeout and four review actions.
- [x] FR09 and FR13 · test_api covers local capture, retries, suppression, lease recovery, queue uniqueness and overlap control. Demo high preview sent locally and low suppressed.
- [x] FR11 · Edge rendered the overview, trend and investigation including the review form. Screenshots in output/playwright. No exhaustive browser pass of every control.
- [x] FR12 · reporter totals matched base tables for 1,080 current observations, USD 57,495 synthetic overall sales and 12 events. See bi.md.
- [x] Evaluation, setup, CI workflow, ERD and pinned uv.lock supplied.
- [x] FR12 extension · Editable Power BI project with 3 pages, 28 visual containers, 5 import tables, 6 relationships and 11 measures. All 37 schema-bearing files validated. Microsoft TOM loaded the semantic model in PowerBI mode. All five partition queries matched reporting views in a single reporter snapshot. See [BI validation](bi.md).
- [x] FR13 extension · Real APScheduler clock triggers for both jobs across two scheduler starts, with next run advanced to one second. Verified 06:00 New York configuration and 15-second outbox interval. One import and 18 detection runs after restart. Full suite 12 passed, one existing Starlette warning. Ruff lint and formatting passed.
- [x] Desktop 2.161.851.0 installed. Refreshed portable model, rendered all three pages, exported `Sentinel.pbix` and reopened the saved report. [Screenshots and validation procedure](bi.md).
- [x] All 11 DAX measures checked in the native engine. Verified all 1,080 daily values, 12 event rows, status matrix and multi-day blank ratios against PostgreSQL. Drill-through isolated event 1 in the project and event 12 in the reopened PBIX.
- [x] Saved a separate Sentinel Connected.pbix with five PostgreSQL Import partitions. Verified every source expression in the Desktop engine against the project. Confirmed the verifier rejects the portable snapshot. The reporting role can execute all five queries.
- [ ] Connected refresh acceptance pending. Desktop requested native query approval. Five partitions reported NoData. Confirm Ready state, compare all imported fields and DAX to the reporting views, then save and reopen the refreshed PBIX.
- [ ] Extended unattended scheduling, live Ollama model test and remote GitHub Actions remain unverified. No installed Ollama or Git remote was found.

## Portfolio bullets
- Built a PostgreSQL and Python monitoring demo with six KPIs and 18 series over 1,200 synthetic transaction lines. Reproduced 1,080 historical evaluations.
- Compared three statistical and business rules over 240 synthetic holdout days. IQR achieved point F1 of 0.818 with four false alerts and eight missed labeled days.
- Tested correction lineage, analyst review and alert deduplication through a local API and Mailpit workflow.
