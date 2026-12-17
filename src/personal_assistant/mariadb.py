"""MariaDB connector with a small SQLite-compatible DB-API surface.

The application uses this adapter to keep SQL differences out of business logic.
Connections are local Unix-socket only; SQLite remains the default backend.
"""
from __future__ import annotations

import os
import re
from contextlib import contextmanager
from typing import Iterator

import pymysql
from pymysql.cursors import DictCursor


class HybridRow(dict):
    """Mapping row that also supports SQLite-style numeric indexing."""
    def __getitem__(self, key):
        if isinstance(key, int):
            try:
                return list(self.values())[key]
            except IndexError:
                raise IndexError(key) from None
        return super().__getitem__(key)


class MariaDBCursor:
    def __init__(self, cursor):
        self._cursor = cursor
        self.lastrowid = cursor.lastrowid

    @property
    def rowcount(self):
        return self._cursor.rowcount

    def fetchone(self):
        row = self._cursor.fetchone()
        return HybridRow(row) if row is not None else None

    def fetchall(self):
        return [HybridRow(row) for row in self._cursor.fetchall()]

    def __iter__(self):
        for row in self._cursor:
            yield HybridRow(row)


def _qmark_to_format(sql: str) -> str:
    """Convert ? placeholders without touching quoted strings or identifiers."""
    out = []
    quote = None
    i = 0
    while i < len(sql):
        ch = sql[i]
        if quote:
            out.append(ch)
            if ch == quote:
                if i + 1 < len(sql) and sql[i + 1] == quote:
                    out.append(sql[i + 1]); i += 1
                else:
                    quote = None
            elif ch == "\\" and quote in ("'", '"') and i + 1 < len(sql):
                out.append(sql[i + 1]); i += 1
        else:
            if ch in ("'", '"', "`"):
                quote = ch; out.append(ch)
            elif ch == "?":
                out.append("%s")
            else:
                out.append(ch)
        i += 1
    return "".join(out)


def translate_sql(sql: str) -> str:
    """Translate the SQLite idioms used by this project into MariaDB syntax."""
    value = sql.strip()
    value = re.sub(r"^INSERT\s+OR\s+IGNORE\s+INTO\b", "INSERT IGNORE INTO", value, flags=re.I)
    value = re.sub(r"^INSERT\s+OR\s+REPLACE\s+INTO\b", "REPLACE INTO", value, flags=re.I)
    # SQLite's excluded.column alias maps to MariaDB VALUES(column).
    if re.search(r"\bON\s+CONFLICT\s*\(", value, flags=re.I):
        value = re.sub(r"\s+ON\s+CONFLICT\s*\([^)]*\)\s+DO\s+UPDATE\s+SET\s+",
                       " ON DUPLICATE KEY UPDATE ", value, flags=re.I)
        value = re.sub(r"excluded\.([A-Za-z_][A-Za-z0-9_]*)",
                       r"VALUES(\1)", value, flags=re.I)
    return _qmark_to_format(value)


class MariaDBConnection:
    def __init__(self, raw):
        self.raw = raw

    def execute(self, sql: str, params=None):
        translated = translate_sql(sql)
        cursor = self.raw.cursor()
        cursor.execute(translated, params or ())
        return MariaDBCursor(cursor)

    def executemany(self, sql: str, params):
        cursor = self.raw.cursor()
        cursor.executemany(translate_sql(sql), params)
        return MariaDBCursor(cursor)

    def commit(self):
        self.raw.commit()

    def rollback(self):
        self.raw.rollback()

    def close(self):
        self.raw.close()

    def __getattr__(self, name):
        return getattr(self.raw, name)


def connect_mariadb(*, database: str | None = None) -> MariaDBConnection:
    raw = pymysql.connect(
        unix_socket=os.getenv("ASSISTANT_MARIADB_SOCKET", "/run/mysqld/mysqld.sock"),
        user=os.getenv("ASSISTANT_MARIADB_USER", "deyaa"),
        database=database or os.getenv("ASSISTANT_MARIADB_DATABASE", "deyaa_assistant"),
        charset="utf8mb4",
        autocommit=False,
        cursorclass=DictCursor,
        connect_timeout=5,
        read_timeout=30,
        write_timeout=30,
    )
    return MariaDBConnection(raw)


@contextmanager
def mariadb_connection(*, database: str | None = None) -> Iterator[MariaDBConnection]:
    conn = connect_mariadb(database=database)
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()