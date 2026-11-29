import pytest

from app import config
from app.integrations import payment_provider
from app.services import payment_service
from tests.conftest import db_execute, hold, make_world


@pytest.fixture
def provider(monkeypatch):
    """Replace the real HTTP call with a fake we control. `calls` records every attempt."""
    state = {"calls": [], "behaviour": lambda n: "ok"}

    def fake_charge(idempotency_key, amount_cents, token):
        state["calls"].append({"key": idempotency_key, "amount": amount_cents, "token": token})
        outcome = state["behaviour"](len(state["calls"]))
        if outcome == "declined":
            raise payment_provider.PaymentDeclined("card declined")
        if outcome == "down":
            raise payment_provider.ProviderUnavailable("timeout")
        return "ch_test"

    monkeypatch.setattr(payment_provider, "charge", fake_charge)
    monkeypatch.setattr(config, "PAYMENT_BACKOFF_SECONDS", 0)  # retries are due immediately
    return state


def run_worker_until_done(client, user, hold_id, limit=20):
    """Call the worker step until this hold's payment is no longer PENDING."""
    for _ in range(limit):
        body = client.get(f"/holds/{hold_id}", headers=user["headers"]).json()
        if body["payment_status"] != "PENDING":
            return body
        payment_service.process_next_due()
    raise AssertionError("payment still pending")


def held(client, user, price_world=None):
    w = price_world or make_world(lockers=1)
    r = hold(client, user, w["session_id"])
    assert r.status_code == 201
    return w, r.json()["hold_id"]


def checkout(client, user, hold_id, token=None):
    return client.post(
        f"/holds/{hold_id}/checkout", json={"payment_token": token} if token else None, headers=user["headers"]
    )


def test_checkout_returns_202_and_does_not_call_the_provider(client, user, provider):
    _, hold_id = held(client, user)
    r = checkout(client, user, hold_id)
    assert r.status_code == 202
    assert r.json() == {"hold_id": hold_id, "payment_status": "PENDING"}
    assert provider["calls"] == []  # the foreign call is NOT in the request path


def test_success_confirms_reservation(client, user, make_another_user, provider):
    w, hold_id = held(client, user)
    checkout(client, user, hold_id)
    body = run_worker_until_done(client, user, hold_id)
    assert body["payment_status"] == "SUCCEEDED"
    assert body["status"] == "CONVERTED"
    reservations = client.get("/me/reservations", headers=user["headers"]).json()
    assert [r["status"] for r in reservations] == ["CONFIRMED"]
    assert provider["calls"][0]["amount"] == 1000
    # the locker stays taken
    assert hold(client, make_another_user(), w["session_id"]).status_code == 409


def test_declined_payment_releases_the_locker(client, user, make_another_user, provider):
    provider["behaviour"] = lambda n: "declined"
    w, hold_id = held(client, user)
    checkout(client, user, hold_id)
    body = run_worker_until_done(client, user, hold_id)
    assert body["payment_status"] == "FAILED"
    assert body["status"] == "RELEASED"
    assert len(provider["calls"]) == 1  # a decline is final, no retry
    assert client.get("/me/reservations", headers=user["headers"]).json() == []
    # compensation worked: someone else can now take the locker
    assert hold(client, make_another_user(), w["session_id"]).status_code == 201


def test_transient_failures_are_retried_with_the_same_idempotency_key(client, user, provider):
    provider["behaviour"] = lambda n: "down" if n <= 2 else "ok"
    _, hold_id = held(client, user)
    checkout(client, user, hold_id)
    body = run_worker_until_done(client, user, hold_id)
    assert body["payment_status"] == "SUCCEEDED"
    assert len(provider["calls"]) == 3
    assert len({c["key"] for c in provider["calls"]}) == 1  # one key for every attempt


def test_giving_up_after_max_attempts_releases_the_locker(client, user, provider):
    provider["behaviour"] = lambda n: "down"
    _, hold_id = held(client, user)
    checkout(client, user, hold_id)
    body = run_worker_until_done(client, user, hold_id)
    assert body["payment_status"] == "FAILED"
    assert body["status"] == "RELEASED"
    assert len(provider["calls"]) == config.PAYMENT_MAX_ATTEMPTS


def test_checkout_twice_creates_one_payment(client, user, provider):
    _, hold_id = held(client, user)
    first = checkout(client, user, hold_id)
    second = checkout(client, user, hold_id)
    assert first.status_code == second.status_code == 202
    assert first.json() == second.json()
    rows = db_execute("SELECT count(*) AS n FROM payments WHERE hold_id = %s", (hold_id,)).fetchone()
    assert rows[0] == 1


def test_other_user_cannot_checkout_my_hold(client, user, make_another_user, provider):
    _, hold_id = held(client, user)
    assert checkout(client, make_another_user(), hold_id).status_code == 403


def test_expired_hold_cannot_be_checked_out(client, user, provider):
    _, hold_id = held(client, user)
    db_execute("UPDATE holds SET expires_at = now() - interval '1 minute' WHERE id = %s", (hold_id,))
    r = checkout(client, user, hold_id)
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "HOLD_NOT_ACTIVE"
