"""Client for the foreign payment service. This is the ONLY place that talks to it over HTTP."""
import httpx

from app import config

TIMEOUT_SECONDS = 3


class PaymentDeclined(Exception):
    """The provider answered and said no. Retrying will not help."""


class ProviderUnavailable(Exception):
    """Timeout, network error or a 5xx answer. The provider may succeed later, so retrying is fine."""


def charge(idempotency_key: str, amount_cents: int, token: str) -> str:
    """Charge once. Returns the provider charge id.

    The Idempotency-Key makes retries safe: if the same key arrives again, the provider returns
    the result of the first call instead of charging the card a second time.
    """
    try:
        response = httpx.post(
            f"{config.PAYMENT_PROVIDER_URL}/charges",
            json={"amount_cents": amount_cents, "token": token},
            headers={"Idempotency-Key": idempotency_key},
            timeout=TIMEOUT_SECONDS,
        )
    except httpx.HTTPError as exc:  # includes timeouts and connection errors
        raise ProviderUnavailable(f"{type(exc).__name__}") from exc

    if response.status_code == 200:
        return response.json()["charge_id"]
    if response.status_code == 402:
        raise PaymentDeclined("card declined")
    raise ProviderUnavailable(f"provider returned HTTP {response.status_code}")
