# Synthetic backtest · seed 317

360 daily values in USD, Gaussian mean 900 and standard deviation 47. Eight isolated ±350 shifts and four 10-day ramps at ±30 per day. Labels include every ramp day. No incident labels enter scoring.
Days 0–27 warm up. Select by point F1 on days 28–119, first candidate breaks ties. Freeze and test days 120–359 (240 scored, eight episodes). Daily rolling history includes earlier anomalies. No missing periods. Threshold half-widths 100/140/180 around 900, Z cutoffs 2/2.5/3, IQR factors 1/1.5/2.

|Method|Selected|TP|FP|FN|Precision|Recall|F1|False per 100|Episodes found|Mean delay days|Score ms|
|---|---|---|---|---|---|---|---|---|---|---|---|
|threshold|140|23|1|12|0.958|0.657|0.780|0.417|8|1.500|0.622|
|rolling_z|2|16|3|19|0.842|0.457|0.593|1.250|8|1.625|38.064|
|iqr|1|27|4|8|0.871|0.771|0.818|1.667|8|0.500|50.632|

Delay counts days to first hit within detected episodes only. Times include scoring and counting on Intel64 Family 6 Model 170 Stepping 4, GenuineIntel with Python 3.13.1. Single local run, no database or I/O. Results describe this generator only. Thresholds benefit from a fixed center. Production data may drift or have seasonal patterns.
