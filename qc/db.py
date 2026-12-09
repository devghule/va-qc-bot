import os

import psycopg
from psycopg.rows import dict_row


def clean_url(raw: str) -> str:
    """Tolerate a common paste mistake: 'DATABASE_URL=...' and/or surrounding quotes."""
    url = raw.strip()
    if url.upper().startswith("DATABASE_URL="):
        url = url.split("=", 1)[1].strip()
    return url.strip("'\"")


def connect() -> psycopg.Connection:
    url = os.environ.get("DATABASE_URL")
    if not url:
        raise RuntimeError("DATABASE_URL is not set (see .env.example)")
    return psycopg.connect(clean_url(url), row_factory=dict_row)
