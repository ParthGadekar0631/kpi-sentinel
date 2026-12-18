# KPI Sentinel
Local decision support for fictional retail data. All samples are synthetic and generated here. No external email or paid AI. See [definitions](docs/catalog.md), [implementation record](docs/checklist.md), [architecture and requirements](docs/contract.md) and [ERD](docs/erd.png).

## First install · PowerShell
Use Python 3.13, uv and Docker Desktop with Linux containers in a fresh checkout. Use the dedicated Compose volume only. Keep .env and the volume together. Setup creates random local passwords and refuses to replace existing secrets.

```powershell
python scripts/setup.py
uv sync --frozen
docker compose up -d --wait db mailpit
$env:PYTHONPATH="src"
uv run alembic upgrade head
uv run python scripts/seed.py
uv run python -m kpi_intelligence.orchestration
docker compose build api
docker compose up -d api dashboard
uv run python scripts/verify.py
```

## Explore the demo
Open the [dashboard](http://127.0.0.1:18501), [FastAPI docs](http://127.0.0.1:18080/docs) and [Mailpit](http://127.0.0.1:18025). Use `docker compose down` to stop and retain the database. Restart with `docker compose up -d db mailpit api dashboard`.

1. Keep Net sales and Overall selected. Three of the 12 synthetic events affect this series. Historical dates are intentional.
2. Open Investigation and select February 1, 2025. Expand sources for the file digest, rule, observation IDs and baseline.
3. Preview the high event while open and check Deliveries. Repeating it cannot queue another delivery. February 28 is below the subscription minimum. Only local capture is supported.
4. Acknowledge with a note, resolve and reopen. Rerun detection on identical data to verify no new events.
5. Optional exercise after verification: import data/sample/hand.csv as a complete five-line snapshot for March 10, 2024 and rerun detection. This adds a day outside the original demo.

## Power BI Desktop

Open the locally generated `powerbi/Sentinel.pbix` for the portable synthetic snapshot or [Sentinel.pbip](powerbi/Sentinel.pbip) for the PostgreSQL project. All three pages rendered in Desktop. All 11 measures passed native checks against the database, including after reopening the export. The PBIX is local and Git-ignored. [Rebuild, refresh, screenshots and acceptance results](docs/bi.md) explain the difference between the snapshot and connected project.

## Reproduction
Set PYTHONPATH to src in each shell. Keep DB_NAME unset for the demo. Run `uv run python scripts/evaluate.py` to regenerate the [synthetic evaluation](docs/evaluation.md). The demo uses default Z parameters. Evaluation uses a separate generator and calibration interval. Run `uv run python scripts/screenshots.py` with Edge installed for the [overview](output/playwright/overview.png) and [investigation](output/playwright/investigation.png).

See [operating instructions and limitations](docs/operations.md), [BI setup](docs/bi.md), [local tests](docs/tests.txt) and [original SQL](docs/schema.sql). Single local analyst, synthetic inputs, deterministic fallback, no external mail. Keep this demo off public networks. No production guarantees.

## Scratch tests

For tests create the isolated scratch database once, then run in a separate shell.
```powershell
docker compose exec -T db createdb -U postgres sentinel_test
$env:DB_NAME="sentinel_test"
$env:PYTHONPATH="src"
uv run alembic upgrade head
uv run pytest -q
```
Tests reset the project tables in sentinel_test and generate local Mailpit messages. The hand fixture has completed revenue 18 + 5 + 7, refunds 3, sales 27, orders 2, AOV 15, return rate 100/3, units 4, quality 100.
