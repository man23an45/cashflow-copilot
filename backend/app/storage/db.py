"""Connections: one short transaction per request, as the signed-in user."""
from __future__ import annotations

import json
import os
from contextlib import contextmanager
from typing import Iterator

import psycopg
from psycopg.rows import dict_row


def _url() -> str:
    url = os.environ.get("SUPABASE_DB_URL", "")
    if not url:
        raise RuntimeError("SUPABASE_DB_URL is not set")
    return url


def _connect() -> psycopg.Connection:
    """A connection that never comes (seen just after a deploy) is given up after 5 seconds and tried once more.
    Nothing has been sent by then, so trying again can't save anything twice."""
    # prepare_threshold=None: the Supabase transaction pooler doesn't keep prepared statements
    how = dict(autocommit=False, prepare_threshold=None, row_factory=dict_row, connect_timeout=5)
    try:
        return psycopg.connect(_url(), **how)
    except psycopg.errors.ConnectionTimeout:
        return psycopg.connect(_url(), **how)


def ping() -> None:
    with _connect() as conn:
        conn.execute("select 1 from public.businesses limit 0")


@contextmanager
def as_user(user_id: str, email: str = "") -> Iterator[psycopg.Cursor]:
    """A transaction that sees only what this user may see (RLS), committed on success."""
    with _connect() as conn:
        with conn.cursor() as cur:
            cur.execute("set local role cashflow_api")
            cur.execute("select set_config('request.jwt.claims', %s, true)",
                        (json.dumps({"sub": user_id, "email": email, "role": "authenticated"}),))
            yield cur
        conn.commit()
