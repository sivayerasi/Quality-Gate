"""`qg doctor`: a health check before a run or a demo (ADR-010). Read-only, except one tiny judge call.

Each check returns (ok, message, how_to_fix). A failed check never stops the others,
so you see every problem at once.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from .config import ConfigError, load_config
from .suite import SuiteError, load_suite, unreviewed


@dataclass
class Check:
    name: str
    ok: bool
    message: str
    fix: str = ""


def mask_account(account: str) -> str:
    """Show only the start and end, so a demo screen does not reveal the full account id."""
    return f"{account[:4]}…{account[-4:]}" if len(account) >= 8 else "…"


def run_doctor(config_path: str, target: str, session_factory: Callable | None = None,
               judge_ping: Callable | None = None) -> list[Check]:
    checks: list[Check] = []

    # 1. settings
    try:
        config = load_config(config_path)
        checks.append(Check("settings", True, f"{config_path} is valid"))
    except ConfigError as e:
        return [Check("settings", False, str(e).splitlines()[0], f"fix {config_path}")]

    # 2. tests
    try:
        t = config.target(target)
        suite = load_suite(t.suite, config)
        todo = unreviewed(suite)
        checks.append(Check("tests", not todo, f"{t.suite}: {len(suite.tests)} tests, "
                            + ("all reviewed" if not todo else f"{len(todo)} not reviewed"),
                            "" if not todo else "review them with qg suite show, then mark reviewed=true"))
    except (ConfigError, SuiteError) as e:
        checks.append(Check("tests", False, str(e).splitlines()[0], "fix the suite file (qg suite validate)"))
        t = config.targets.get(target)

    # 3. aws login
    try:
        import boto3
        base = boto3.Session(profile_name=config.aws_profile, region_name=config.region)
        account = base.client("sts").get_caller_identity()["Account"]
        checks.append(Check("aws login", True, f"account {mask_account(account)} ({config.aws_profile})"))
    except Exception as e:
        checks.append(Check("aws login", False, f"{type(e).__name__}", f"run: aws sso login --profile {config.aws_profile}"))
        return checks  # nothing else can work without a login

    # 4. role
    try:
        from .aws import get_session
        session = (session_factory or get_session)(config)
        arn = session.client("sts").get_caller_identity()["Arn"]
        who = arn.split(":")[-1]
        role_ok = not config.runner_role_name or f"/{config.runner_role_name}/" in arn
        checks.append(Check("role", role_ok, f"running as {who}",
                            "" if role_ok else f"cannot switch to {config.runner_role_name}"))
    except Exception as e:
        checks.append(Check("role", False, f"{type(e).__name__}: {e}"[:160],
                            f"create the {config.runner_role_name} role (iam/), or remove runner_role_name"))
        return checks

    # 5. agent
    runtime_name = t.runtime_name if t else ""
    try:
        control = session.client("bedrock-agentcore-control")
        status, kwargs = None, {}
        while status is None:
            page = control.list_agent_runtimes(**kwargs)
            for r in page.get("agentRuntimes", []):
                if r.get("agentRuntimeName") == runtime_name:
                    status = r.get("status", "?")
            if not page.get("nextToken"):
                break
            kwargs = {"nextToken": page["nextToken"]}
        checks.append(Check("agent", status == "READY", f"{runtime_name} is {status or 'NOT FOUND'}",
                            "" if status == "READY" else "deploy it: cd targets/<target> && agentcore deploy"))
    except Exception as e:
        checks.append(Check("agent", False, f"{type(e).__name__}"[:160], "check the role can list runtimes"))

    # 6. logs
    try:
        from .traces import find_agent_log_group
        find_agent_log_group(session.client("logs"), runtime_name)
        checks.append(Check("logs", True, "log folder found"))
    except Exception as e:
        checks.append(Check("logs", False, f"{type(e).__name__}: {e}"[:160], "invoke the agent once, then retry"))

    # 7. chaos secret
    if t and t.chaos_secret_name:
        try:
            session.client("secretsmanager").get_secret_value(SecretId=t.chaos_secret_name)
            checks.append(Check("chaos secret", True, "readable"))
        except Exception as e:
            checks.append(Check("chaos secret", False, f"{type(e).__name__}"[:160],
                                "deploy the target (creates the secret) and check the role"))

    # 8. judge model (one tiny call)
    try:
        if judge_ping:
            judge_ping(config, session)
        else:
            session.client("bedrock-runtime").converse(
                modelId=config.models.judge.model_id,
                messages=[{"role": "user", "content": [{"text": "Reply with OK."}]}],
                inferenceConfig={"maxTokens": 5})
        checks.append(Check("judge", True, f"{config.models.judge.model_id} answered"))
    except Exception as e:
        checks.append(Check("judge", False, f"{type(e).__name__}"[:160], "check model access and the role"))
    return checks


def render(checks: list[Check]) -> str:
    lines = [f"  {'✅' if c.ok else '❌'} {c.name:<13} {c.message}" + (f"\n       → {c.fix}" if not c.ok and c.fix else "")
             for c in checks]
    passed = sum(c.ok for c in checks)
    status = "READY" if passed == len(checks) else "NOT READY"
    return "\n".join(lines + [f"{status}: {passed}/{len(checks)} checks passed"])
