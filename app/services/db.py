"""Optional Postgres hub storage used when DATABASE_URL is set."""

from __future__ import annotations

from typing import Any

from app.core.config import get_settings

STORES = (
    "reports",
    "cnn_pending",
    "cnn_results",
    "forecasts",
    "hitl_reviews",
    "alerts",
)


def postgres_enabled() -> bool:
    return bool(get_settings().database_url.strip())


def _connect():
    import psycopg

    return psycopg.connect(get_settings().database_url)


def _assert_store(store: str) -> None:
    if store not in STORES:
        raise ValueError(f"unknown hub store {store}")


def ensure_schema() -> None:
    if not postgres_enabled():
        return
    with _connect() as conn:
        with conn.cursor() as cur:
            for store in STORES:
                cur.execute(
                    f"""
                    CREATE TABLE IF NOT EXISTS {store} (
                        id TEXT PRIMARY KEY,
                        payload JSONB NOT NULL
                    )
                    """
                )
        conn.commit()


def load_payload(store: str, default: Any) -> Any:
    _assert_store(store)
    ensure_schema()
    with _connect() as conn:
        with conn.cursor() as cur:
            cur.execute(f"SELECT payload FROM {store} WHERE id = %s", ("hub",))
            row = cur.fetchone()
    if row is None:
        return default
    return row[0]


def save_payload(store: str, payload: Any) -> None:
    from psycopg.types.json import Jsonb

    _assert_store(store)
    ensure_schema()
    with _connect() as conn:
        with conn.cursor() as cur:
            cur.execute(
                f"""
                INSERT INTO {store} (id, payload)
                VALUES (%s, %s)
                ON CONFLICT (id) DO UPDATE SET payload = EXCLUDED.payload
                """,
                ("hub", Jsonb(payload)),
            )
        conn.commit()


def clear_store(store: str) -> None:
    if not postgres_enabled():
        return
    _assert_store(store)
    ensure_schema()
    with _connect() as conn:
        with conn.cursor() as cur:
            cur.execute(f"DELETE FROM {store}")
        conn.commit()
