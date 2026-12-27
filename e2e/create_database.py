"""Create the empty database named in E2E_DATABASE_URL if it does not exist."""
import os
from urllib.parse import urlsplit, urlunsplit

import psycopg2
from psycopg2 import sql

parts = urlsplit(os.environ["E2E_DATABASE_URL"])
name = parts.path.lstrip("/")
if not name.endswith("_e2e"):
    raise SystemExit("The browser tests delete all data. Their database must be named *_e2e.")
connection = psycopg2.connect(urlunsplit(parts._replace(path="/postgres")))
connection.autocommit = True  # CREATE DATABASE does not work inside a transaction.
with connection.cursor() as cursor:
    cursor.execute("SELECT 1 FROM pg_database WHERE datname = %s", (name,))
    if not cursor.fetchone():
        cursor.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
connection.close()
