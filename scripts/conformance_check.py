"""Conformance check: call the RUNNING service and verify every response against openapi.json.

For each call it checks that the status code is documented for that operation and that the
JSON body matches the documented schema.

Usage (service, mock provider and seed data must be in place):
    python -m scripts.conformance_check --base-url http://localhost:8000
"""
import argparse
import json
import pathlib
import sys
import uuid

import httpx
import jsonschema

from scripts.race_test import create_world

CONTRACT = json.loads((pathlib.Path(__file__).resolve().parent.parent / "openapi.json").read_text())
passed = 0


def check(resp: httpx.Response, method: str, template: str, expected: int) -> None:
    """template is the path as written in openapi.json, for example /holds/{hold_id}."""
    global passed
    responses = CONTRACT["paths"][template][method.lower()]["responses"]
    spec = responses.get(str(resp.status_code))
    assert resp.status_code == expected, f"{method} {template}: expected {expected}, got {resp.status_code} {resp.text}"
    assert spec is not None, f"{method} {template}: status {resp.status_code} is not documented"
    content = spec.get("content", {}).get("application/json")
    if content:
        schema = {**content["schema"], "components": CONTRACT["components"]}
        jsonschema.Draft202012Validator(schema).validate(resp.json())
    passed += 1
    print(f"ok  {method:6} {template} -> {resp.status_code}")


def register_and_login(client) -> dict:
    email = f"conf_{uuid.uuid4().hex[:10]}@example.com"
    body = {"email": email, "password": "password123"}
    check(client.post("/auth/register", json=body), "POST", "/auth/register", 201)
    r = client.post("/auth/login", json=body)
    check(r, "POST", "/auth/login", 200)
    return {"Authorization": "Bearer " + r.json()["access_token"]}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", default="http://localhost:8000")
    args = parser.parse_args()
    session_id = create_world(1)

    with httpx.Client(base_url=args.base_url, timeout=30) as client:
        me = register_and_login(client)
        check(client.get("/health/live"), "GET", "/health/live", 200)
        check(client.get("/health/ready"), "GET", "/health/ready", 200)
        check(client.get("/locations/loc_demo/sessions"), "GET", "/locations/{location_id}/sessions", 200)
        check(client.get(f"/sessions/{session_id}/availability"), "GET", "/sessions/{session_id}/availability", 200)

        r = client.post(f"/sessions/{session_id}/holds", json={"size": "large"},
                        headers={**me, "Idempotency-Key": str(uuid.uuid4())})
        check(r, "POST", "/sessions/{session_id}/holds", 201)
        hold_id = r.json()["hold_id"]
        check(client.get(f"/holds/{hold_id}", headers=me), "GET", "/holds/{hold_id}", 200)
        check(client.post(f"/holds/{hold_id}/checkout", json={"payment_token": "tok_ok"}, headers=me),
              "POST", "/holds/{hold_id}/checkout", 202)
        check(client.get("/me/reservations", headers=me), "GET", "/me/reservations", 200)

        # The documented error responses
        check(client.get(f"/holds/{hold_id}"), "GET", "/holds/{hold_id}", 401)
        check(client.get("/holds/hld_does_not_exist", headers=me), "GET", "/holds/{hold_id}", 404)
        check(client.post(f"/sessions/{session_id}/holds", json={"size": "large"}, headers=me),
              "POST", "/sessions/{session_id}/holds", 400)  # missing Idempotency-Key
        other = register_and_login(client)
        check(client.get(f"/holds/{hold_id}", headers=other), "GET", "/holds/{hold_id}", 403)

    print(f"PASS: {passed} responses match the contract")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (AssertionError, jsonschema.ValidationError) as exc:
        print("FAIL:", exc)
        sys.exit(1)
