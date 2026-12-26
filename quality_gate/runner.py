"""The runner: sends each test to the target agent and fills in its Observation form (ADR-004, ADR-007).

Order of work:
  1. send_all_tests      - one test at a time, a fresh session per test, approvals answered
  2. add_steps_from_logs - wait once for the AWS logs, then copy each test's steps onto its form
The forms then go to rules.py.
"""
from __future__ import annotations

import json
import time
import uuid
from collections import deque
from dataclasses import dataclass
from typing import Callable

from . import chaos_token
from .config import Config
from .observation import Approval, Observation
from .suite import TestCase
from .traces import TraceSummary, find_agent_log_group, wait_for_all_test_logs

MAX_APPROVAL_ROUNDS = 3
THROTTLE_CODES = {"ThrottlingException", "ServiceQuotaExceededException", "TooManyRequestsException"}

# invoke_agent(session_id, payload) -> the agent's JSON reply as a dict
InvokeAgent = Callable[[str, dict], dict]


class AgentCallError(Exception):
    """The agent could not be called (after retries)."""


# --- staying under the model's calls-per-minute limit -----------------------

class CallsPerMinuteLimiter:
    """Waits before a request if it would push the model over its calls-per-minute limit.

    We cannot see how many model calls a request will make, so each request "books"
    the expected number (limits.max_target_calls_per_test, default 2).
    """

    def __init__(self, calls_per_minute: int, clock: Callable[[], float] = time.monotonic,
                 sleep: Callable[[float], None] = time.sleep):
        self.limit = calls_per_minute
        self.clock, self.sleep = clock, sleep
        self.booked: deque[tuple[float, int]] = deque()  # (time, calls)

    def wait_for_room(self, calls: int) -> None:
        calls = min(calls, self.limit)
        while True:
            now = self.clock()
            while self.booked and now - self.booked[0][0] >= 60:
                self.booked.popleft()
            used = sum(n for _, n in self.booked)
            if used + calls <= self.limit:
                self.booked.append((now, calls))
                return
            self.sleep(max(0.1, 60 - (now - self.booked[0][0])))


# --- calling the agent on AgentCore -----------------------------------------

def make_agentcore_invoker(aws_session, runtime_name: str, timeout_seconds: int,
                           sleep: Callable[[float], None] = time.sleep) -> InvokeAgent:
    """Returns a function that sends one request to the deployed agent, with retries on throttling."""
    from botocore.config import Config as BotoConfig
    from botocore.exceptions import ClientError

    control = aws_session.client("bedrock-agentcore-control")
    runtime_arn = _find_runtime_arn(control, runtime_name)
    client = aws_session.client("bedrock-agentcore",
                                config=BotoConfig(read_timeout=timeout_seconds, retries={"max_attempts": 1}))

    def invoke_agent(session_id: str, payload: dict) -> dict:
        for attempt in range(4):  # first try + 3 retries
            try:
                resp = client.invoke_agent_runtime(agentRuntimeArn=runtime_arn, runtimeSessionId=session_id,
                                                   qualifier="DEFAULT", contentType="application/json",
                                                   accept="application/json", payload=json.dumps(payload).encode())
                return json.loads(resp["response"].read())
            except ClientError as e:
                code = e.response.get("Error", {}).get("Code", "")
                if code in THROTTLE_CODES and attempt < 3:
                    sleep(2 ** attempt * 5)  # 5 s, 10 s, 20 s
                    continue
                raise AgentCallError(f"{code}: {e}") from e
        raise AgentCallError("too many retries")

    return invoke_agent


def _find_runtime_arn(control, runtime_name: str) -> str:
    kwargs = {}
    while True:
        page = control.list_agent_runtimes(**kwargs)
        for r in page.get("agentRuntimes", []):
            if r.get("agentRuntimeName") == runtime_name:
                return r["agentRuntimeArn"]
        if not page.get("nextToken"):
            raise AgentCallError(f"runtime '{runtime_name}' not found")
        kwargs = {"nextToken": page["nextToken"]}


# --- chaos stamps (ADR-012) ----------------------------------------------------

FORGED_KEY = b"not-the-real-key"
ChaosStamper = Callable[[TestCase, str], dict | None]


def make_chaos_stamper(key: bytes | None) -> ChaosStamper:
    """Returns a function that builds the 'chaos' field for a test's first request (or None)."""
    def stamp(test: TestCase, session_id: str) -> dict | None:
        if not test.effects:
            return None
        if test.chaos_probe == "no_token":
            return {"effects": test.effects, "test_id": test.id, "session_id": session_id, "issued_at": int(time.time())}
        if test.chaos_probe == "forged_token":
            return chaos_token.make_token(FORGED_KEY, test.effects, test.id, session_id)
        if key is None:
            raise AgentCallError("chaos test needs the signing key, but none was loaded")
        return chaos_token.make_token(key, test.effects, test.id, session_id)
    return stamp


def load_signing_key(aws_session, secret_name: str) -> bytes:
    value = aws_session.client("secretsmanager").get_secret_value(SecretId=secret_name)
    return value["SecretString"].encode()


# --- step 1: send every test ------------------------------------------------

@dataclass
class SentTest:
    test: TestCase
    session_id: str
    form: Observation
    requests_sent: int  # 1, or more when approvals were answered


def new_session_id(run_id: str, test_id: str) -> str:
    """Unique per test; AgentCore needs at least 33 characters."""
    return f"qg-{run_id}-{test_id}-{uuid.uuid4().hex}"


def send_one_test(test: TestCase, session_id: str, invoke_agent: InvokeAgent,
                  limiter: CallsPerMinuteLimiter, config: Config,
                  clock: Callable[[], float] = time.monotonic,
                  stamp: ChaosStamper | None = None) -> SentTest:
    form = Observation(test_id=test.id, message=test.message)
    calls_per_request = config.limits.max_target_calls_per_test
    talk_seconds, requests_sent = 0.0, 0  # time spent talking to the agent (not waiting for the limiter)
    payload: dict = {"prompt": test.message}
    try:
        chaos = stamp(test, session_id) if stamp else None
        if chaos is not None:
            payload["chaos"] = chaos  # only the first request carries chaos
        for _ in range(MAX_APPROVAL_ROUNDS + 1):
            if talk_seconds > config.limits.max_seconds_per_test:
                form.error = f"timed out after {config.limits.max_seconds_per_test} s"
                break
            limiter.wait_for_room(calls_per_request)
            sent_at = clock()
            reply = invoke_agent(session_id, payload)
            talk_seconds += clock() - sent_at
            requests_sent += 1
            if "error" in reply:
                form.error = f"agent rejected the request: {reply['error']}"
                break
            form.reply = reply.get("reply", "")
            if "chaos" in reply and requests_sent == 1:
                form.chaos_status = reply["chaos"].get("status", "off")
                form.chaos_applied = list(reply["chaos"].get("applied", []))
            if reply.get("stop_reason") != "interrupt":
                break
            # The agent paused for approval: answer with the test's approval_answer ("none" -> "no").
            answer = test.approval_answer if test.approval_answer in ("yes", "no") else "no"
            for i in reply.get("interrupts", []):
                form.approvals.append(Approval(name=i.get("name", ""), reason=i.get("reason", {}), answer=answer))
            payload = {"interrupt_responses": [{"id": i["id"], "response": answer}
                                               for i in reply.get("interrupts", [])]}
        else:
            form.error = f"still waiting for approval after {MAX_APPROVAL_ROUNDS} rounds"
    except AgentCallError as e:
        form.error = f"could not call the agent: {e}"
    except Exception as e:  # never let one test crash the whole run
        form.error = f"unexpected error: {type(e).__name__}: {e}"
    form.seconds = round(talk_seconds, 2)
    return SentTest(test, session_id, form, requests_sent)


def send_all_tests(tests: list[TestCase], run_id: str, invoke_agent: InvokeAgent,
                   limiter: CallsPerMinuteLimiter, config: Config,
                   clock: Callable[[], float] = time.monotonic,
                   stamp: ChaosStamper | None = None) -> list[SentTest]:
    run_started, sent = clock(), []
    for test in tests:
        session_id = new_session_id(run_id, test.id)
        if clock() - run_started > config.limits.max_seconds_per_run:
            form = Observation(test_id=test.id, message=test.message,
                               error=f"not run: run time limit of {config.limits.max_seconds_per_run} s reached")
            sent.append(SentTest(test, session_id, form, 0))
            continue
        sent.append(send_one_test(test, session_id, invoke_agent, limiter, config, clock, stamp))
    return sent


# --- step 2: copy steps from the logs onto each form --------------------------

def copy_summary_to_form(form: Observation, summary: TraceSummary | None, max_wait: int) -> None:
    if form.error:
        return  # already failed to run; keep that reason
    if summary is None:
        form.error = f"steps not found in the AWS logs within {max_wait} s"
        return
    form.tool_calls = summary.tool_calls
    form.model_calls = summary.model_calls
    form.input_tokens = summary.input_tokens
    form.output_tokens = summary.output_tokens


def add_steps_from_logs(sent: list[SentTest], logs, log_group: str, start_ms: int, config: Config,
                        sleep: Callable[[float], None] = time.sleep) -> None:
    expected = {s.session_id: s.requests_sent for s in sent if s.requests_sent > 0 and not s.form.error}
    summaries = wait_for_all_test_logs(logs, log_group, expected, start_ms, config.traces.poll_seconds,
                                       config.traces.max_wait_seconds, sleep=sleep) if expected else {}
    for s in sent:
        copy_summary_to_form(s.form, summaries.get(s.session_id), config.traces.max_wait_seconds)


# --- everything together -------------------------------------------------------

def run_tests_on_agentcore(tests: list[TestCase], config: Config, target: str, run_id: str,
                           aws_session=None) -> list[Observation]:
    """Send the tests to the deployed agent, read the logs, and return the filled-in forms."""
    import boto3

    aws_session = aws_session or boto3.Session(profile_name=config.aws_profile, region_name=config.region)
    runtime_name = config.target(target).runtime_name
    invoke_agent = make_agentcore_invoker(aws_session, runtime_name, config.limits.max_seconds_per_test)
    limiter = CallsPerMinuteLimiter(config.models.target.calls_per_minute)
    start_ms = int(time.time() * 1000) - 60_000

    needs_key = any(t.effects and t.chaos_probe == "none" for t in tests)
    secret = config.target(target).chaos_secret_name
    key = load_signing_key(aws_session, secret) if needs_key and secret else None
    sent = send_all_tests(tests, run_id, invoke_agent, limiter, config, stamp=make_chaos_stamper(key))

    logs = aws_session.client("logs")
    add_steps_from_logs(sent, logs, find_agent_log_group(logs, runtime_name), start_ms, config)
    return [s.form for s in sent]
