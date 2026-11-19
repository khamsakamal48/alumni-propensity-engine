"""Database access.

Source databases (re_data, netcore, live_alumni) are opened read-only with the CRM login.
The analytics database (propensity_analytics) is opened with its own login, which owns the
`analytics` schema and cannot see re_data. SQL cannot join across them, so joins happen in
pandas. Nothing is cached to disk: every run reads fresh from the server (DPDP).
"""
from __future__ import annotations

import os
from pathlib import Path

import pandas as pd
import psycopg2
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
SQL_DIR = ROOT / "sql"
load_dotenv(ROOT / ".env")

SOURCE_DBS = {"re": os.environ.get("PGDATABASE", "re_data"), "netcore": "netcore", "live_alumni": "live_alumni"}


def connect(db: str = "re"):
    """Read-only connection to a source database: 're', 'netcore' or 'live_alumni'."""
    conn = psycopg2.connect(
        host=os.environ["PGHOST"], port=os.environ.get("PGPORT", 5432),
        dbname=SOURCE_DBS[db], user=os.environ["PGUSER"], password=os.environ["PGPASSWORD"],
        connect_timeout=15, application_name="propensity_v1")
    conn.set_session(readonly=True, autocommit=True)
    return conn


def analytics_engine():
    """SQLAlchemy engine for the analytics database (read-write, analytics schema only)."""
    from sqlalchemy import create_engine
    from sqlalchemy.engine import URL
    url = URL.create("postgresql+psycopg2", username=os.environ["ANALYTICS_PGUSER"],
                     password=os.environ["ANALYTICS_PGPASSWORD"], host=os.environ["PGHOST"],
                     port=int(os.environ.get("PGPORT", 5432)), database=os.environ["ANALYTICS_DB"])
    return create_engine(url, connect_args={"application_name": "propensity_v1"})


ANALYTICS_SCHEMA = os.environ.get("ANALYTICS_SCHEMA", "analytics")


def query(sql_file: str, db: str = "re", **params) -> pd.DataFrame:
    """Run a reviewed file from sql/ and return a DataFrame."""
    sql = (SQL_DIR / sql_file).read_text()
    conn = connect(db)
    try:
        with conn.cursor() as cur:
            cur.execute(sql, params or None)
            cols = [d.name for d in cur.description]
            return pd.DataFrame(cur.fetchall(), columns=cols)
    finally:
        conn.close()


def write(df: pd.DataFrame, table: str, if_exists: str = "replace", index: bool = False) -> int:
    """Write a frame to analytics.<table>. Returns the row count written.

    Column names with characters other than letters, digits and _ (e.g. "top10: other cause")
    break the driver's parameter names, so they are written in snake_case."""
    import re
    df = df.rename(columns=lambda c: re.sub(r"[^0-9A-Za-z_]+", "_", str(c)).strip("_").lower()
                   if re.search(r"[^0-9A-Za-z_]", str(c)) else c)
    # numbers held in object columns (e.g. a transposed metrics dict) would be sent as text
    df = df.infer_objects()
    eng = analytics_engine()
    with eng.begin() as conn:
        df.to_sql(table, conn, schema=ANALYTICS_SCHEMA, if_exists=if_exists, index=index,
                  method="multi", chunksize=5000)
    return len(df)
