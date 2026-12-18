import secrets
from pathlib import Path

with Path(".env").open("x") as f:
    for key in ("DB_SECRET", "APP_SECRET", "BI_SECRET"):
        print(key + "=" + secrets.token_hex(24), file=f)
