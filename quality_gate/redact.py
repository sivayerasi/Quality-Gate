"""Hide account-specific details before anything is saved to the public repo (CR-2, ADR-010)."""
from __future__ import annotations

import re

ACCOUNT_IN_ARN = re.compile(r"(arn:aws[a-zA-Z-]*:[a-z0-9-]*:[a-z0-9-]*:)(\d{12})(:)")
SSO_ROLE_SUFFIX = re.compile(r"(AWSReservedSSO_[A-Za-z]+_)[0-9a-f]{8,}")
ACCESS_KEY_ID = re.compile(r"\b(?:AKIA|ASIA|AROA|AIDA)[A-Z0-9]{16}\b")  # AWS key / role / user ids
RUNTIME_RANDOM_ID = re.compile(r"(qg[a-z0-9_]*-)[A-Za-z0-9]{10}(?=[-/\"'\s]|$)")


def redact(text: str, account_ids: list[str] = ()) -> str:
    """Replace known account ids anywhere, account ids inside ARNs, SSO role suffixes and runtime ids."""
    for acct in account_ids:
        if acct:
            text = text.replace(acct, "<ACCOUNT_ID>")
    text = ACCESS_KEY_ID.sub("<AWS_KEY_ID>", text)
    text = ACCOUNT_IN_ARN.sub(r"\1<ACCOUNT_ID>\3", text)
    text = SSO_ROLE_SUFFIX.sub(r"\1<ID>", text)
    text = RUNTIME_RANDOM_ID.sub(r"\1<ID>", text)
    return text


def find_secrets(text: str, account_ids: list[str] = ()) -> list[str]:
    """Anything that still looks like an account id after redaction (used as a final safety check)."""
    found = [a for a in account_ids if a and a in text]
    found += [m.group(2) for m in ACCOUNT_IN_ARN.finditer(text)]
    found += [m.group(0)[:8] + "…" for m in ACCESS_KEY_ID.finditer(text)]
    return sorted(set(found))
