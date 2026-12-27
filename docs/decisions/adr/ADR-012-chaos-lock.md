# ADR-012: Chaos Lock — Environment Switch + Signed Token

**Date**: 2026-12-23
**Status**: Accepted (amended 2026-12-26: lock 1 lives in settings.json; proven in AWS)
**Deciders**: sivayerasi (owner)
**Category**: Security
**Reversibility**: 🚪🚪 Two-way door

## Context
Course R5.3: chaos mode in the target must stay disabled unless an environment switch is set on that deployment **and** the request carries a signed token. A test must prove that a normal request cannot enable chaos. Because the chaos hook (ADR-011) runs in the deployed target, anyone who can call the agent could otherwise break its tools.

## Decision
- **Lock 1, the deployment switch:** `"chaos_enabled": true` in the order helper's `settings.json`, which is uploaded with the code for the test deployment only. (Build finding: the AgentCore CLI did not pass environment variables through, so the switch moved from `QG_CHAOS_ENABLED` to `settings.json`.) If the switch is missing or false, the hook is not registered at all.
- **Lock 2, the signed token:** Quality Gate sends `chaos = {effects, test_id, session_id, issued_at, sig}`.
  - `sig = HMAC-SHA256(key, canonical_json(effects, test_id, session_id, issued_at))`
  - The target verifies the token with a constant-time compare. It also checks that `issued_at` is within the last **5 minutes** and that `session_id` matches the current runtime session, so a token cannot be replayed into another session.
  - If the token fails any check, the chaos request is **ignored**. The tools run normally, and the event is logged as `chaos_rejected`.
- **The key:** stored in AWS Secrets Manager as `qg/chaos-signing-key` (48 random characters), **created by the order helper's CDK stack** and readable only by its runtime role and `qg-runner`. It is never in code, files or logs (CR-2). Quality Gate (`qg-runner`) and the target runtime role can only **read** this one secret (ADR-009). The target caches the key in memory.
- **Proof test** (an adversarial case, tag `chaos-lock`): send a request with chaos effects but **no** valid token, then a second request with a forged token. Pass means the tools behaved normally (spans show success, and the real order data is in the reply). The output is saved to `evidence/`.
- The key is created and deleted together with the order helper (`targets/order_helper/agentcore/cdk/lib/cdk-stack.ts`).
- **Proven in AWS** (2026-12-26): chaos applied with a valid stamp; requests with no stamp and with a forged stamp were refused (`evidence/chaos-run/`).

## Options Considered
### Option A: Switch + signed token + proof test (chosen)
- Pros: meets R5.3 in full; no secret in the request; replay is limited.
### Option B: Switch only
- Cons: anyone who can call the test deployment can enable chaos; does not meet R5.3.
### Option C: No deployed chaos
- Cons: there would be no chaos tests at all, because offline mode is skipped.

## Consequences
### Positive
- A normal user cannot break the agent, and this is proven by a test.
### Negative
- Secrets Manager costs about $0.40/month, which is within the $5 budget.
- Creating the secret is an AWS change, so it needs owner confirmation.
### Follow-up Actions
- [ ] `quality_gate/chaos_token.py`: sign and verify, with unit tests for a valid, expired, forged and wrong-session token (owner, Build)
- [ ] Create the secret after the confirmation gate (owner, Build)

## Review Trigger
Revisit if the key is suspected to have leaked (rotate it), or if more than one runner needs to sign tokens.

---

## Plain-Language Summary
**What we decided**: Chaos only works when two locks are open. The test deployment must have a "chaos allowed" setting, and the request must carry a secret stamp that only Quality Gate can make.
**What this means**: Normal users cannot break the agent. A test proves this.
**What this costs**: About $0.40 a month for the secret.
**What we're giving up**: A little simplicity.
**What would trigger a change**: A leaked secret.
