# ADR-009: Least-Privilege IAM Role for Quality Gate

**Date**: 2026-12-23
**Status**: Accepted (amended 2026-12-23: chaos secret)
**Deciders**: sivayerasi (owner)
**Category**: Security
**Reversibility**: 🚪🚪 Two-way door

## Context
The owner's SSO login has AdministratorAccess in a **shared** account (<ACCOUNT_ID>, which hosts 6 other agents). NFR security and CR-2 say: no admin, no stored keys, least privilege. Quality Gate has three needs: invoke the target runtime, read its spans, and call the judge and generator models.

## Decision
- Create the IAM role **`qg-runner`**. The trust policy allows only the owner's SSO role (`<SSO_ADMIN_ROLE>`) in this account to assume it.
- Quality Gate assumes `qg-runner` at startup through the SSO profile. Credentials are short-lived and nothing is stored.
- Permissions (all limited to us-east-1):

| Action | Resource |
|---|---|
| `bedrock-agentcore:InvokeAgentRuntime` | `arn:aws:bedrock-agentcore:us-east-1:<ACCOUNT_ID>:runtime/qg*` |
| `logs:FilterLogEvents`, `logs:DescribeLogGroups` | The `qg*` runtime log groups `/aws/bedrock-agentcore/runtimes/qg*` (amended 2026-12-25: spans are there, not in `aws/spans`) |
| `bedrock-agentcore:ListAgentRuntimes` | Read-only, used to find the runtime ARN by name |
| `bedrock:InvokeModel`, `bedrock:InvokeModelWithResponseStream` | Nova Pro and Claude Sonnet inference profiles and their foundation models only |
| `secretsmanager:GetSecretValue` | Only the secret `qg/chaos-signing-key` (ADR-012) |
| `cloudformation:DescribeStacks`, `bedrock-agentcore:ListAgentRuntimes` | Read-only, used by `qg teardown-check` to confirm cleanup |

- No permission to create, delete or modify resources. No access to any non-`qg` runtime.
- **Deploying targets** (`agentcore deploy`, `remove`) is not done by Quality Gate. The owner does it manually with their own login, after the deploy target confirmation gate.
- All Quality Gate resources use the `qg` prefix.
- The **target's** runtime role also gets `secretsmanager:GetSecretValue` on `qg/chaos-signing-key`, so it can verify chaos tokens.

## Options Considered
### Option A: A dedicated limited role (chosen)
- Pros: a bug in Quality Gate cannot harm the shared account; meets CR-2 and the NFRs.
- Cons: one-time setup; it creates an IAM resource in the shared account.
### Option B: Use admin now, restrict later
- Pros: no setup.
- Cons: breaks the NFR ("no admin"); risky in a shared account.

## Consequences
### Positive
- Small blast radius, and the permissions are easy to show the instructor.
### Negative
- Creating the role is an IAM change. It **requires the deploy target confirmation gate** (show the account, then ask for an explicit yes) in Build.
- If the policy is too narrow, calls fail with AccessDenied. Fix by adding the single missing action, never by widening to `*`.
### Follow-up Actions
- [ ] Write the role as code (a policy JSON file in the repo) and apply it after confirmation (owner, Build)
- [ ] Add a `qg doctor` command that checks the role can be assumed and has the needed access (owner, Build)

## Review Trigger
Revisit when CI/CD needs its own identity (D11).

---

## Plain-Language Summary
**What we decided**: Quality Gate gets its own limited AWS role. It can only ask questions to `qg` agents, read their logs, use its two AI models, and read the one chaos secret.
**What this means**: Even if Quality Gate has a bug, it cannot break anything in your team's shared account.
**What this costs**: About 15 minutes of setup, and no money.
**What we're giving up**: The convenience of using full admin access.
**What would trigger a change**: Adding CI/CD later.
