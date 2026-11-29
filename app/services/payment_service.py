import logging

from app import config
from app.db import pool
from app.errors import Forbidden, HoldNotActive, NotFound
from app.ids import new_id
from app.integrations import payment_provider
from app.repositories import holds as holds_repo
from app.repositories import payments as payments_repo
from app.repositories import reservations as reservations_repo
from app.repositories import sessions as sessions_repo

logger = logging.getLogger("synclocker.payments")

# After checkout the hold is kept alive at least this long, so it cannot expire while we retry.
HOLD_EXTENSION_SECONDS = 120


def checkout(user_id: str, hold_id: str, token: str) -> dict:
    """Accept a checkout. This does NOT call the payment provider.

    It only records a PENDING payment and returns. The background worker does the slow,
    failure-prone call later (see process_next_due). That keeps the foreign call off the
    request's critical path.
    """
    with pool.connection() as conn:
        hold = holds_repo.get_for_update(conn, hold_id)  # row lock: two checkouts of one hold queue up
        if hold is None:
            raise NotFound("Hold not found")
        if hold["user_id"] != user_id:
            raise Forbidden()

        # Idempotent: a retried checkout returns the existing payment instead of creating a second.
        existing = payments_repo.get_by_hold(conn, hold_id)
        if existing is not None:
            return {"hold_id": hold_id, "payment_status": existing["status"]}

        if hold["status"] != "HELD" or hold["overdue"]:
            raise HoldNotActive()

        session = sessions_repo.get(conn, hold["session_id"])
        holds_repo.extend_to_at_least(conn, hold_id, HOLD_EXTENSION_SECONDS)
        payments_repo.insert(conn, new_id("pay"), hold_id, user_id, session["price_cents"], token)
        return {"hold_id": hold_id, "payment_status": "PENDING"}


def process_next_due() -> bool:
    """Worker step: handle one due payment. Returns False if there was nothing to do.

    The HTTP call is NOT inside a database transaction, so a slow provider never holds a
    database connection or lock: 1. claim (short transaction)  2. call provider  3. record result.
    """
    with pool.connection() as conn:
        payment = payments_repo.claim_due(conn)
    if payment is None:
        return False

    try:
        # The payment id is the idempotency key: every retry of this payment sends the same key.
        payment_provider.charge(payment["id"], payment["amount_cents"], payment["payment_token"])
    except payment_provider.PaymentDeclined as exc:
        _fail(payment, str(exc))
    except payment_provider.ProviderUnavailable as exc:
        if payment["attempts"] >= config.PAYMENT_MAX_ATTEMPTS:
            _fail(payment, f"gave up after {payment['attempts']} attempts: {exc}")
        else:
            delay = config.PAYMENT_BACKOFF_SECONDS * 2 ** (payment["attempts"] - 1)  # 2s, 4s, 8s
            with pool.connection() as conn:
                payments_repo.schedule_retry(conn, payment["id"], delay, str(exc))
            logger.warning("payment %s attempt %s failed (%s), retry in %.0fs",
                           payment["id"], payment["attempts"], exc, delay)
    else:
        _succeed(payment)
    return True


def _succeed(payment: dict) -> None:
    """Paid: turn the hold into a confirmed reservation."""
    with pool.connection() as conn:
        hold = holds_repo.get(conn, payment["hold_id"])
        reservations_repo.insert(conn, new_id("res"), hold["session_id"], hold["locker_id"], hold["id"], hold["user_id"])
        holds_repo.set_status(conn, hold["id"], "CONVERTED")
        payments_repo.mark_succeeded(conn, payment["id"])
    logger.info("payment %s succeeded", payment["id"])


def _fail(payment: dict, reason: str) -> None:
    """Compensation: the payment finally failed, so give the locker back."""
    with pool.connection() as conn:
        payments_repo.mark_failed(conn, payment["id"], reason)
        holds_repo.set_status(conn, payment["hold_id"], "RELEASED")
    logger.warning("payment %s failed: %s. Hold %s released", payment["id"], reason, payment["hold_id"])
