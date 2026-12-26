"""Chaos lock 2: the signed stamp (ADR-012, course R5.3).

Quality Gate signs each chaos request with a secret key (HMAC-SHA256).
The order helper checks the stamp with its own copy of the key.
A stamp is only valid for one session and for 5 minutes.

The order helper has its own copy of `verify_token` (targets/order_helper/app/agent/chaos_lock.py),
because it is uploaded on its own. A unit test checks that both copies agree.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import time

MAX_AGE_SECONDS = 300


def _message(effects: dict, test_id: str, session_id: str, issued_at: int) -> bytes:
    """The exact text that gets signed. Sorted keys so both sides build the same text."""
    return json.dumps({"effects": effects, "test_id": test_id, "session_id": session_id, "issued_at": issued_at},
                      sort_keys=True, separators=(",", ":")).encode()


def sign(key: bytes, effects: dict, test_id: str, session_id: str, issued_at: int) -> str:
    return hmac.new(key, _message(effects, test_id, session_id, issued_at), hashlib.sha256).hexdigest()


def make_token(key: bytes, effects: dict, test_id: str, session_id: str, now: float | None = None) -> dict:
    issued_at = int(now if now is not None else time.time())
    return {"effects": effects, "test_id": test_id, "session_id": session_id, "issued_at": issued_at,
            "sig": sign(key, effects, test_id, session_id, issued_at)}


def verify_token(token: dict, key: bytes, session_id: str, now: float | None = None,
                 max_age: int = MAX_AGE_SECONDS) -> tuple[bool, str]:
    """Returns (ok, reason). Every check must pass."""
    if not isinstance(token, dict):
        return False, "no token"
    try:
        effects, test_id = token["effects"], token["test_id"]
        token_session, issued_at, sig = token["session_id"], int(token["issued_at"]), token["sig"]
    except (KeyError, TypeError, ValueError):
        return False, "token is missing fields"
    if token_session != session_id:
        return False, "token is for a different session"
    age = (now if now is not None else time.time()) - issued_at
    if age < -30 or age > max_age:
        return False, "token expired"
    expected = sign(key, effects, test_id, token_session, issued_at)
    if not hmac.compare_digest(expected, str(sig)):   # constant-time compare
        return False, "bad signature"
    return True, "ok"
