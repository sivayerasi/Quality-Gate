# Security note: AWS access key id in evidence traces (2026-12-27)

**What happened:** `qg evidence` copied AgentCore trace spans into `evidence/trace-*.json`. The AWS OpenTelemetry
botocore instrumentation in the order helper writes the attribute `aws.auth.account.access_key` (an access key **id**)
on every span. Our redaction did not cover it, and commit `ed124f9` pushed it to the public repo. GitHub secret
scanning reported it.

**Impact:** low. It was a **temporary** key id (`ASIA…`) of the order helper's runtime role, not the owner's login or
`qg-runner`. No secret access key or session token was in the files (checked). A key id alone cannot sign requests.

**Actions:**
1. `quality_gate/redact.py` now hides all AWS key/role/user ids (`AKIA|ASIA|AROA|AIDA…`), and the evidence check
   refuses to finish if any remain. Evidence rebuilt and pushed (`11fc9bc`). Unit test added.
2. Revoked all older sessions of the runtime role (inline policy `AWSRevokeOlderSessions`, deny for tokens issued before
   2026-12-27T03:05:03Z). The leaked key no longer works. Verified the order helper still runs with fresh credentials.
3. Git history still contains the old (now useless) key id. History was not rewritten (destructive, not needed after revoke).
   The GitHub alert should be closed as "revoked".

**Follow-up:** remove `AWSRevokeOlderSessions` before teardown so the stack can delete the role.
