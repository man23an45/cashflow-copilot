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


@contextmanager
def as_user(user_id: str, email: str = "") -> Iterator[psycopg.Cursor]:
    """A transaction that sees only what this user may see (RLS), committed on success."""
    # prepare_threshold=None: the Supabase transaction pooler doesn't keep prepared statements
    with psycopg.connect(_url(), autocommit=False, prepare_threshold=None, row_factory=dict_row) as conn:
        with conn.cursor() as cur:
            cur.execute("set local role cashflow_api")
            cur.execute("select set_config('request.jwt.claims', %s, true)",
                        (json.dumps({"sub": user_id, "email": email, "role": "authenticated"}),))
            yield cur
        conn.commit()
