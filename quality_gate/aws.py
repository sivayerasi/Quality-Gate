"""One place to get AWS access for Quality Gate (ADR-009).

If qg.config.json sets "runner_role_name", Quality Gate logs in with your SSO profile and then
switches to that limited role (sts:AssumeRole). Every AWS call then uses only the role's permissions.
Without it, your SSO profile is used directly.
"""
from __future__ import annotations

from string import Template
from pathlib import Path

from .config import Config

_cache: dict[str, object] = {}


def get_session(config: Config, base_session=None):
    """A boto3 Session for Quality Gate's AWS calls (cached for the whole run)."""
    key = f"{config.aws_profile}|{config.region}|{config.runner_role_name}"
    if key in _cache:
        return _cache[key]
    import boto3

    base = base_session or boto3.Session(profile_name=config.aws_profile, region_name=config.region)
    if not config.runner_role_name:
        _cache[key] = base
        return base
    account = base.client("sts").get_caller_identity()["Account"]
    creds = base.client("sts").assume_role(
        RoleArn=f"arn:aws:iam::{account}:role/{config.runner_role_name}",
        RoleSessionName="quality-gate", DurationSeconds=3600)["Credentials"]
    session = boto3.Session(aws_access_key_id=creds["AccessKeyId"], aws_secret_access_key=creds["SecretAccessKey"],
                            aws_session_token=creds["SessionToken"], region_name=config.region)
    _cache[key] = session
    return session


def foundation_model(model_id: str) -> str:
    """'us.amazon.nova-pro-v1:0' -> 'amazon.nova-pro-v1:0' (cross-region profiles start with a geo prefix)."""
    parts = model_id.split(".", 1)
    return parts[1] if parts[0] in ("us", "eu", "apac", "global") and len(parts) == 2 else model_id


def render_policy(template_path: Path, config: Config, account_id: str) -> str:
    """Fill the placeholders in iam/*.json (the files in git never contain the account id)."""
    return Template(Path(template_path).read_text()).substitute(
        ACCOUNT_ID=account_id, REGION=config.region,
        JUDGE_MODEL=config.models.judge.model_id, GENERATOR_MODEL=config.models.generator.model_id,
        JUDGE_FOUNDATION_MODEL=foundation_model(config.models.judge.model_id),
        GENERATOR_FOUNDATION_MODEL=foundation_model(config.models.generator.model_id))
