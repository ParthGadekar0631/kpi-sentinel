"""Validate Power BI report definitions against Microsoft-hosted JSON schemas."""

import json
from functools import cache
from pathlib import Path
from urllib.parse import urlparse

import httpx
from jsonschema import Draft7Validator
from referencing import Registry, Resource
from referencing.jsonschema import DRAFT7


@cache
def fetch(url):
    parsed = urlparse(url)
    if (
        parsed.scheme != "https"
        or parsed.netloc != "developer.microsoft.com"
        or not parsed.path.startswith("/json-schemas/fabric/")
    ):
        raise ValueError("Unexpected schema origin")
    response = httpx.get(url, timeout=30)
    response.raise_for_status()
    return Resource.from_contents(response.json(), default_specification=DRAFT7)


def validate():
    registry = Registry(retrieve=fetch)
    count = 0
    for path in sorted(Path("powerbi").rglob("*")):
        if ".pbi" in path.parts or path.suffix not in (".pbip", ".pbism", ".pbir", ".json"):
            continue
        data = json.loads(path.read_bytes())
        schema = fetch(data["$schema"]).contents
        for error in Draft7Validator(schema, registry=registry).iter_errors(data):
            raise ValueError(f"{path} {error.json_path} {error.message}")
        count += 1
    print(f"PASS · {count} Power BI project and report documents against Microsoft schemas")


if __name__ == "__main__":
    validate()
