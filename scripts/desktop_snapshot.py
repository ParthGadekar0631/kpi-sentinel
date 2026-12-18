"""Stage a portable, synthetic Desktop project without storing PostgreSQL credentials."""

import json
from datetime import date
from pathlib import Path
from shutil import copy2, copytree, ignore_patterns

from check_bi import MODEL, ROOT, import_rows, read

from kpi_intelligence.db import connect


def scalar(value):
    if value is None:
        return "null"
    if isinstance(value, date):
        return f"#datetime({value.year},{value.month},{value.day},0,0,0)"
    if isinstance(value, bool):
        return str(value).lower()
    if isinstance(value, str):
        return '"' + value.replace("#(", "#(#)(").replace('"', '""') + '"'
    return str(value)


def stage():
    dest = Path(".local/portable")
    dest.mkdir(exist_ok=True)
    copy2(ROOT / "Sentinel.pbip", dest)
    for folder in ("Sentinel.Report", "Sentinel.SemanticModel"):
        copytree(ROOT / folder, dest / folder, ignore=ignore_patterns(".pbi"), dirs_exist_ok=True)
    doc = read(MODEL)
    types = {
        "dateTime": "datetime",
        "int64": "Int64.Type",
        "boolean": "logical",
        "string": "text",
        "double": "number",
    }
    with connect("reporter").begin() as c:
        c.exec_driver_sql("set transaction isolation level repeatable read, read only")
        for table in doc["model"]["tables"]:
            rows = import_rows(c, table)
            fields = ",".join(
                '#"' + col["sourceColumn"] + '"=' + types[col["dataType"]]
                for col in table["columns"]
            )
            values = ",".join(
                "{" + ",".join(map(scalar, rows[k].values())) + "}" for k in sorted(rows)
            )
            table["partitions"][0]["source"]["expression"] = (
                f"#table(type table [{fields}],{{{values}}})"
            )
            print(table["name"], len(rows))
    (dest / MODEL.relative_to(ROOT)).write_text(json.dumps(doc, indent=2) + "\n", encoding="utf8")


if __name__ == "__main__":
    stage()
