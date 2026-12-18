import platform
import random
from pathlib import Path
from statistics import mean
from time import perf_counter

from kpi_intelligence.detection import Rule, score

rng = random.Random(317)
values = [round(rng.gauss(900, 47), 2) for i in range(360)]
episodes = [(i, i + 1, 350 if i % 2 else -350) for i in [42, 79, 108, 141, 180, 201, 260, 309]]
episodes.extend([(55, 65, 30), (150, 160, -30), (224, 234, 30), (325, 335, -30)])
labels = set()
for start, end, step in episodes:
    for j in range(start, end):
        labels.add(j)
        values[j] += step * (j - start + 1)


def evaluate(rule, period):
    hits = set()
    for i in period:
        output = score(rule, values[i], values[max(0, i - 28) : i])
        assert "skip" not in output
        if output["severity"]:
            hits.add(i)
    tp = len(hits & labels)
    fp = len(hits - labels)
    fn = len(labels.intersection(period) - hits)
    delay = []
    for a, b, _ in episodes:
        detected = hits.intersection(range(a, b))
        if detected:
            delay.append(min(detected) - a)
    return [
        tp,
        fp,
        fn,
        tp / (tp + fp) if hits else None,
        tp / (tp + fn),
        2 * tp / (2 * tp + fp + fn),
        100 * fp / len(period),
        len(delay),
        mean(delay) if delay else None,
    ]


lines = [
    "# Synthetic backtest · seed 317",
    "",
    "360 daily values in USD, Gaussian mean 900 and standard deviation 47. Eight isolated ±350 shifts and four 10-day ramps at ±30 per day. Labels include every ramp day. No incident labels enter scoring.",
    "Days 0–27 warm up. Select by point F1 on days 28–119, first candidate breaks ties. Freeze and test days 120–359 (240 scored, eight episodes). Daily rolling history includes earlier anomalies. No missing periods. Threshold half-widths 100/140/180 around 900, Z cutoffs 2/2.5/3, IQR factors 1/1.5/2.",
    "",
    "|Method|Selected|TP|FP|FN|Precision|Recall|F1|False per 100|Episodes found|Mean delay days|Score ms|",
    "|---|---|---|---|---|---|---|---|---|---|---|---|",
]
for method, grid in [
    ("threshold", [100, 140, 180]),
    ("rolling_z", [2, 2.5, 3]),
    ("iqr", [1, 1.5, 2]),
]:

    def candidate(v, method=method):
        if method == "threshold":
            return Rule(method=method, lower=900 - v, upper=900 + v, medium=50, high=100)
        return Rule(method=method, cutoff=v)

    best = max(grid, key=lambda v: evaluate(candidate(v), range(28, 120))[5])
    rule = candidate(best)
    start = perf_counter()
    stats = evaluate(rule, range(120, 360))
    ms = 1000 * (perf_counter() - start)
    lines.append(
        "|"
        + "|".join(
            "N/A" if x is None else f"{x:.3f}" if isinstance(x, float) else str(x)
            for x in [method, best, *stats, ms]
        )
        + "|"
    )
lines.extend(
    [
        "",
        "Delay counts days to first hit within detected episodes only. Times include scoring and counting on "
        + platform.processor()
        + " with Python "
        + platform.python_version()
        + ". Single local run, no database or I/O. Results describe this generator only. Thresholds benefit from a fixed center. Production data may drift or have seasonal patterns.",
    ]
)
Path("docs/evaluation.md").write_text("\n".join(lines) + "\n", encoding="utf8")
