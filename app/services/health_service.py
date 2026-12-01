from app.db import pool
from app.errors import NotReady


def check_ready() -> None:
    """Readiness: can we reach the database? (Liveness needs no check: if we answer, we are alive.)"""
    try:
        with pool.connection(timeout=2) as conn:
            conn.execute("SELECT 1")
    except Exception as exc:
        raise NotReady() from exc
