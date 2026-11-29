"""A fake payment provider, run as a SEPARATE process: python -m uvicorn mock_provider.main:app --port 9000

It behaves like a real one (idempotency key, declines, slow answers, outages) so we can test failures.
The token in the request decides what happens:
  tok_ok        always succeeds
  tok_declined  always answers 402 (card declined)
  tok_flaky     answers 503 for the first 2 calls with the same key, then succeeds
Charges live in memory only; restarting this process clears them.
"""
import uuid

from fastapi import FastAPI, Header
from fastapi.responses import JSONResponse

app = FastAPI(title="Mock payment provider")
_charges: dict[str, dict] = {}   # Idempotency-Key -> charge
_calls: dict[str, int] = {}      # Idempotency-Key -> number of calls seen


@app.post("/charges")
def create_charge(body: dict, idempotency_key: str = Header(alias="Idempotency-Key")):
    _calls[idempotency_key] = _calls.get(idempotency_key, 0) + 1
    token = body.get("token")

    # Same key again: return the first result, never charge twice.
    if idempotency_key in _charges:
        return _charges[idempotency_key]

    if token == "tok_declined":
        return JSONResponse(status_code=402, content={"error": "card_declined"})
    if token == "tok_flaky" and _calls[idempotency_key] <= 2:
        return JSONResponse(status_code=503, content={"error": "temporarily_unavailable"})

    charge = {"charge_id": "ch_" + uuid.uuid4().hex[:12], "amount_cents": body.get("amount_cents")}
    _charges[idempotency_key] = charge
    return charge


@app.get("/charges")
def list_charges():
    """For the demo: shows how many charges really exist."""
    return {"count": len(_charges), "charges": list(_charges.values())}
