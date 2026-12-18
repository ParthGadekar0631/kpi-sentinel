# Sentinel · Power BI Desktop

Open the locally generated `powerbi/Sentinel.pbix` in Power BI Desktop. It contains the synthetic Jan 1–Mar 1, 2025 snapshot. Refresh inside this PBIX reloads its embedded Power Query tables. It does not fetch newer batches.

[Open the connected project](../powerbi/Sentinel.pbip) with both sibling folders present to refresh from PostgreSQL. The project uses the same report definition, relationships and measures. It contains no cached data or passwords. Only the data source expressions differ in the portable build.

## Native acceptance · Desktop 2.161.851.0 x64

Installed the Microsoft package with WinGet. Desktop loaded and refreshed all five snapshot tables. All three pages rendered. Saved as a Power BI file, reopened the exported PBIX in a new Desktop process and repeated the local DAX comparison without refreshing. The opening page displayed Overall sales of $57,495, 1,140 orders and 1,140 units. The checks cover the embedded snapshot and independently executed PostgreSQL SQL. Desktop's interactive PostgreSQL authentication and direct connector refresh were not exercised.

- [Performance](screenshots/performance.jpeg) and [register](screenshots/register.jpeg) show the rendered cards, charts, daily breakdown and status matrix.
- [Event 1](screenshots/detail.jpeg) was selected via right-click → Drill through → Finding detail in the staging project. Both tables isolated the Feb 1 Overall sales finding, $2,400 against $906.29, high severity.
- [Event 12](screenshots/pbix-event-12.jpeg) was selected the same way in the reopened PBIX. Both tables isolated Feb 28 East average order value, $191.60 against $57.57, low severity. The saved file predates this filter.
- [Native DAX results](desktop-results.txt) cover all 11 measures, including blank multi-day ratios, 1,080 daily results, all 12 findings and the severity/status matrix. Dollar values above are rounded for display. The comparison uses a numeric tolerance of 1e-8 absolute or 1e-12 relative.
- PBIX SHA-256 at export was `0C4965BF8177E7D165C06FAD52EF95BEBF6C8D37E5CA421F8BF18C0CD933F2D9`. Binary reports are intentionally ignored by Git.

## Rebuild and verify the portable report

Run only against the dedicated synthetic database. The export embeds the selected data, so review any replacement source before distribution. Close the staging project before rebuilding.

```powershell
$env:PYTHONPATH="src"
uv run python scripts/check_bi.py
uv run python scripts/desktop_snapshot.py
```

The builder copies the report and model into .local/portable and materializes all five Import queries under a single read-only repeatable-read transaction. Open .local/portable/Sentinel.pbip, click Refresh now, verify the landing page, then use F12 and choose Power BI file (*.pbix). Save a new local file and reopen it. For automated tests use PowerShell 7 and the net6.0 folder from [ADOMD.NET 19.120.4](https://www.nuget.org/packages/Microsoft.AnalysisServices.AdomdClient/19.120.4). Supply the reopened report's local Analysis Services port. The command below assumes only this Desktop report is open.

```powershell
$ports = @(Get-ChildItem "$env:LOCALAPPDATA/Microsoft/Power BI Desktop/AnalysisServicesWorkspaces/*/Data/msmdsrv.port.txt")
if ($ports.Count -ne 1) { throw 'Select the Sentinel workspace first' }
$port = [int](Get-Content -LiteralPath $ports[0].FullName -Encoding Unicode -Raw)
./scripts/desktop_dax.ps1 -Port $port -Library .local/adomd/lib/net6.0
uv run python scripts/compare_dax.py
```

## Report pages

1. **Retail performance** shows a date range and single region, three additive cards, sales and order trends and six daily metrics. The region selector starts at Overall. Measures fall back to Overall without a single region. Select one region at a time. Never add Overall to the regional rows.
2. **Anomaly register** covers all series by default. Filter dates, metric, region, severity and observation revision. Compare the severity matrix with event rows. An event is a finding for one observation and rule, not a distinct business incident.
3. **Finding detail** accepts anomaly ID as a drill-through field. Review the original bounds, percentage change, method, version, direction, severity and revision state. For source files and evidence use GET /api/v1/anomalies/{id} in [FastAPI](http://127.0.0.1:18080/docs).

## Direct PostgreSQL validation

The locally generated `powerbi/Sentinel Connected.pbix` is the separate Import-mode report with native PostgreSQL queries. **Initial refresh pending.** The saved file has the connection definitions and no loaded rows. The portable report remains available for offline use.

Desktop opened the connected project and saved a separate PBIX. The running model exposed all five expected PostgreSQL partition expressions. Each matched the project exactly. The first refresh reached the Native Database Query prompt. All five partitions still reported NoData at the last check. SQL-only checks passed as reporter, including 1,080 observations, 12 findings and USD 57,495 Overall sales. These are comparison targets until the connected Desktop refresh succeeds.

For the first refresh, review the five read-only statements in Desktop. They reference public.v_current_kpi and public.v_anomaly_register. Use Database authentication and the local reporting role described below. Do not put BI_SECRET in a query, screenshot or report. Allow the batch to finish before starting the checks. Keep the warehouse stable through export and reconciliation.

Use the port of the connected report. Close other Desktop reports before using the single-port lookup above. The TOM check uses the same local Microsoft.AnalysisServices library as check_model.ps1. Run in PowerShell 7 with PYTHONPATH set to src and DB_NAME unset.

```powershell
./scripts/check_connected.ps1 -Port $port
if (-not $?) { throw 'Connected model is not ready' }
./scripts/desktop_dax.ps1 -Port $port
if (-not $?) { throw 'DAX read failed' }
uv run python scripts/compare_dax.py
```

The connection check rejects embedded snapshots, changed source expressions and unprocessed partitions. The DAX comparison checks all projected fields and primary keys across both facts and all three dimensions, then verifies daily measures, totals, event values and the severity matrix. Save the refreshed PBIX, reopen it and repeat with its new port to confirm persisted data.

## Refresh the PostgreSQL project in Desktop

Start the seeded database with `docker compose up -d --wait db`. Open the project in a recent Power BI Desktop with project and enhanced report format support. Refresh all tables after ingestion and detection finish. Authenticate to PostgreSQL at `127.0.0.1:55437`, database `sentinel`, with database user `reporter` and the local BI_SECRET from .env. Use the local instance only. Review the five read-only native SELECT queries before approving them. Keep credentials out of source control. Save a separate local PBIX after refresh if needed. A PBIX may contain imported data.

The semantic model projects the two reporting views into FactKPI at current observation grain and FactAnomaly at finding grain. Each has single-direction many-to-one relationships to DimMetric, DimSeries and DimDate. Dimension queries union keys from both views, including historical-only events. Calendar days cover the inclusive range in America/New_York. Rates are already in percentage points. Multi-day AOV and rates return blank. Current findings refer to the observation revision and can include an older rule version. The two amount columns for sales and AOV use USD.

## Validation record

[Recorded reconciliation](bi-results.txt) uses the seeded January 1 through March 1, 2025 synthetic demo. Run from the repository root in PowerShell with DB_NAME unset.

```powershell
$env:PYTHONPATH="src"
uv run python scripts/check_bi.py
uv run python scripts/check_pbir.py
```

The first check reads SQL from the actual M partitions, runs it as reporter inside one read-only repeatable-read transaction and compares IDs, values, labels, dates and dimension mappings with the views. It checks all six relationships, visual field references and canvas bounds. The second downloads Microsoft JSON schemas and validates the 37 project and report documents. Both passed. PowerShell 7 also loaded the model in PowerBI mode with [Microsoft.AnalysisServices 19.120.4](https://www.nuget.org/packages/Microsoft.AnalysisServices/19.120.4). To reproduce, extract that NuGet package and run `./scripts/check_model.ps1 -Library .local/tom/lib/net6.0` with the extracted library path. Deserialization checks structure only.

| Synthetic snapshot | Net sales USD | Orders | Units |
|---|---:|---:|---:|
| Overall | 57,495 | 1,140 | 1,140 |
| East | 33,272 | 600 | 600 |
| West | 24,223 | 540 | 540 |

Expected from PostgreSQL for [Desktop DAX queries](../powerbi/reconciliation.dax) after refresh

- 1,080 current rows, 60 dates, six metrics, 18 series. Twelve findings, all open and current, four per severity. These counts can change after reviews, corrections or new rules.
- March 1 Overall shows USD 861 sales, 19 orders, 19 units, USD 47.89 AOV, 5% returns and 100% quality.
- In Desktop, run each EVALUATE block in DAX query view. Confirm the totals and daily values above. Check that a register row opens only that anomaly in detail and that cleared filters restore the expected counts. Capture the new version and screenshots when validating a subsequent build.

Format references include [Microsoft report projects](https://learn.microsoft.com/en-us/power-bi/developer/projects/projects-report), [semantic model projects](https://learn.microsoft.com/en-us/power-bi/developer/projects/projects-dataset) and [PostgreSQL connector](https://learn.microsoft.com/en-us/power-query/connectors/postgresql).
