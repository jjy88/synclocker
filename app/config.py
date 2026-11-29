import os


def _required(name: str) -> str:
    value = os.environ.get(name)
    if not value:
        raise RuntimeError(f"Missing required environment variable: {name}")
    return value


# Secrets and connection strings come from the environment only, never from source code.
DATABASE_URL = _required("DATABASE_URL")
JWT_SECRET = _required("JWT_SECRET")
JWT_ALGORITHM = "HS256"
JWT_EXPIRE_MINUTES = int(os.environ.get("JWT_EXPIRE_MINUTES", "60"))
HOLD_TTL_MINUTES = int(os.environ.get("HOLD_TTL_MINUTES", "10"))

# Payment integration (tuning values, not secrets, so they have defaults).
PAYMENT_PROVIDER_URL = os.environ.get("PAYMENT_PROVIDER_URL", "http://localhost:9000")
PAYMENT_MAX_ATTEMPTS = int(os.environ.get("PAYMENT_MAX_ATTEMPTS", "4"))
PAYMENT_BACKOFF_SECONDS = float(os.environ.get("PAYMENT_BACKOFF_SECONDS", "2"))
PAYMENT_WORKER_ENABLED = os.environ.get("PAYMENT_WORKER_ENABLED", "true").lower() == "true"
