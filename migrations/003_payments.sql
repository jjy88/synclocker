-- Migration 003: payments for checkout. One payment per hold.
-- A payment is a row in a work queue: the background worker picks rows with status PENDING.

CREATE TABLE payments (
    id              TEXT PRIMARY KEY,
    hold_id         TEXT NOT NULL UNIQUE REFERENCES holds (id),
    user_id         TEXT NOT NULL REFERENCES users (id),
    amount_cents    INTEGER NOT NULL CHECK (amount_cents >= 0),
    payment_token   TEXT NOT NULL,
    status          TEXT NOT NULL CHECK (status IN ('PENDING', 'SUCCEEDED', 'FAILED')),
    attempts        INTEGER NOT NULL DEFAULT 0,
    next_attempt_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    last_error      TEXT
);
