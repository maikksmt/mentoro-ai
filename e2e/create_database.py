"""Create the empty database named in E2E_DATABASE_URL if it does not exist."""
import os
from urllib.parse import urlsplit, urlunsplit

import psycopg2
from database import checked
from psycopg2 import sql

try:
    parts = urlsplit(checked(os.environ["E2E_DATABASE_URL"]))
except RuntimeError as refused:
    raise SystemExit(str(refused)) from None
name = parts.path.lstrip("/")
connection = psycopg2.connect(urlunsplit(parts._replace(path="/postgres")))
connection.autocommit = True  # CREATE DATABASE does not work inside a transaction.
with connection.cursor() as cursor:
    cursor.execute("SELECT 1 FROM pg_database WHERE datname = %s", (name,))
    if not cursor.fetchone():
        cursor.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
connection.close()
