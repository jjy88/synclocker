def insert(conn, hold_id: str, session_id: str, locker_id: str, user_id: str, ttl_minutes: int):
    return conn.execute(
        "INSERT INTO holds (id, session_id, locker_id, user_id, status, expires_at) "
        "VALUES (%s, %s, %s, %s, 'HELD', now() + make_interval(mins => %s)) "
        "RETURNING id, locker_id, status, expires_at",
        (hold_id, session_id, locker_id, user_id, ttl_minutes),
    ).fetchone()


def get(conn, hold_id: str):
    return conn.execute(
        "SELECT id, session_id, locker_id, user_id, status, expires_at, (expires_at <= now()) AS overdue "
        "FROM holds WHERE id = %s",
        (hold_id,),
    ).fetchone()


def get_for_update(conn, hold_id: str):
    """Same as get, but locks the hold row until the transaction ends."""
    return conn.execute(
        "SELECT id, session_id, locker_id, user_id, status, expires_at, (expires_at <= now()) AS overdue "
        "FROM holds WHERE id = %s FOR UPDATE",
        (hold_id,),
    ).fetchone()


def extend_to_at_least(conn, hold_id: str, seconds: int) -> None:
    conn.execute(
        "UPDATE holds SET expires_at = GREATEST(expires_at, now() + make_interval(secs => %s)) WHERE id = %s",
        (seconds, hold_id),
    )


def set_status(conn, hold_id: str, status: str) -> None:
    conn.execute("UPDATE holds SET status = %s WHERE id = %s", (status, hold_id))
