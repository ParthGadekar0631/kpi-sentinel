import os
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy import URL, create_engine, text

load_dotenv(Path(".env"))


def connect(user="analyst"):
    host = os.getenv("DB_HOST", "127.0.0.1")
    database = os.getenv("DB_NAME", "sentinel")
    if host not in ("db", "127.0.0.1") or database not in ("sentinel", "sentinel_test"):
        raise ValueError("Dedicated local DB required")
    key = {"analyst": "APP_SECRET", "postgres": "DB_SECRET", "reporter": "BI_SECRET"}[user]
    return create_engine(
        URL.create(
            "postgresql+psycopg",
            user,
            os.environ[key],
            host,
            5432 if host == "db" else 55437,
            database,
        ),
        hide_parameters=True,
    )


def query(c, sql, **params):
    return c.execute(text(sql), params).mappings()


def one(c, sql, **params):
    return query(c, sql, **params).first()


def lock(c):
    c.exec_driver_sql("select pg_advisory_xact_lock(40291)")
