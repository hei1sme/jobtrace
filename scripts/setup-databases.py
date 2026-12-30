"""Create this project's two additional local databases without dropping existing data."""

import os

import psycopg
from psycopg import sql
from psycopg.conninfo import conninfo_to_dict

options = conninfo_to_dict(os.environ["DATABASE_URL"])
options["dbname"] = "postgres"
with psycopg.connect(**options, autocommit=True) as conn:
    for name in ("jobtrace_test", "airflow_meta"):
        if not conn.execute("select 1 from pg_database where datname=%s", (name,)).fetchone():
            conn.execute(sql.SQL("create database {}").format(sql.Identifier(name)))
print("Local test and Airflow metadata databases ready; existing data preserved")
