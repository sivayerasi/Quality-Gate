"""Chaos locks for the order helper (ADR-012, course R5.3).

Lock 1: settings.json "chaos_enabled" must be true for this deployment.
Lock 2: the request must carry a valid signed stamp from Quality Gate.
The secret key is read from AWS Secrets Manager, never from code or files.

`verify_token` is a copy of quality_gate/chaos_token.py (this folder is uploaded on its own).
"""
from __future__ import annotations

import hashlib
import hmac
import json
import time

MAX_AGE_SECONDS = 300
_key_cache: dict[str, bytes] = {}


def _message(effects, test_id, session_id, issued_at) -> bytes:
    return json.dumps({"effects": effects, "test_id": test_id, "session_id": session_id, "issued_at": issued_at},
                      sort_keys=True, separators=(",", ":")).encode()


def verify_token(token, key: bytes, session_id: str, now=None, max_age: int = MAX_AGE_SECONDS) -> tuple[bool, str]:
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
    expected = hmac.new(key, _message(effects, test_id, token_session, issued_at), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected, str(sig)):
        return False, "bad signature"
    return True, "ok"


def load_key(secret_name: str, region: str) -> bytes:
    """Read the signing key from Secrets Manager once, then keep it in memory."""
    if secret_name not in _key_cache:
        import boto3
        value = boto3.client("secretsmanager", region_name=region).get_secret_value(SecretId=secret_name)
        _key_cache[secret_name] = value["SecretString"].encode()
    return _key_cache[secret_name]


def check_chaos_request(token, session_id: str, settings: dict, key_loader=load_key) -> tuple[dict, str]:
    """Decide whether this request may use chaos. Returns (effects to apply, status text)."""
    if token is None:
        return {}, "off"                                     # normal request, no chaos asked
    if not settings.get("chaos_enabled"):
        return {}, "rejected: chaos is switched off for this deployment"   # lock 1
    try:
        key = key_loader(settings["chaos_secret_name"], settings["region"])
    except Exception as e:  # never break the agent because of chaos
        return {}, f"rejected: signing key unavailable ({type(e).__name__})"
    ok, reason = verify_token(token, key, session_id)       # lock 2
    if not ok:
        return {}, f"rejected: {reason}"
    return dict(token["effects"]), "applied"
