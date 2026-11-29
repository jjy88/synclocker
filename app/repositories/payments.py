def insert(conn, payment_id: str, hold_id: str, user_id: str, amount_cents: int, token: str) -> None:
    conn.execute(
        "INSERT INTO payments (id, hold_id, user_id, amount_cents, payment_token, status) "
        "VALUES (%s, %s, %s, %s, %s, 'PENDING')",
        (payment_id, hold_id, user_id, amount_cents, token),
    )


def get_by_hold(conn, hold_id: str):
    return conn.execute("SELECT id, hold_id, status FROM payments WHERE hold_id = %s", (hold_id,)).fetchone()


def claim_due(conn):
    """Take the oldest PENDING payment that is due and count one attempt on it."""
    return conn.execute(
        "UPDATE payments SET attempts = attempts + 1 "
        "WHERE id = (SELECT id FROM payments WHERE status = 'PENDING' AND next_attempt_at <= now() "
        "            ORDER BY next_attempt_at LIMIT 1) "
        "RETURNING id, hold_id, user_id, amount_cents, payment_token, attempts"
    ).fetchone()


def mark_succeeded(conn, payment_id: str) -> None:
    conn.execute("UPDATE payments SET status = 'SUCCEEDED', last_error = NULL WHERE id = %s", (payment_id,))


def mark_failed(conn, payment_id: str, error: str) -> None:
    conn.execute("UPDATE payments SET status = 'FAILED', last_error = %s WHERE id = %s", (error, payment_id))


def schedule_retry(conn, payment_id: str, delay_seconds: float, error: str) -> None:
    conn.execute(
        "UPDATE payments SET next_attempt_at = now() + make_interval(secs => %s), last_error = %s WHERE id = %s",
        (delay_seconds, error, payment_id),
    )
