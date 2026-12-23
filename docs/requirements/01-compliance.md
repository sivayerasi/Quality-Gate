# Compliance & Data Landscape: Quality Gate

**Date**: 2026-12-23 | **Author**: sivayerasi | **Status**: Complete

## Summary
This is a solo learning project and all of its data is fake. No regulations apply.

## Frameworks
- None apply. GDPR, HIPAA, SOC2 and PCI-DSS are out of scope, because there is no real personal, health, card or customer data.
- EU AI Act: not applicable. This is an internal developer tool with no end users.

## Data Types
| Data | Sensitive? | Where |
|---|---|---|
| Fake orders and customers in target agents | No | In memory or in code |
| Generated tests, runs, traces, judge verdicts | No | Local files (`tests/`, reports) |
| AgentCore traces and logs | No | CloudWatch, us-east-1 |
| AWS credentials | **Yes** | SSO profile only. Never in code, files or logs. |

## Residency
- AWS us-east-1. There is no legal residency requirement.

## Audit
- No auditor. The `report.json` and `report.md` files from each run are the record.

## Retention
- Reports: kept locally until the owner deletes them.
- CloudWatch logs: short retention (suggested 7 days) to stay within the $5/month budget.

## Third Parties
- AWS only (Bedrock models, AgentCore, CloudWatch). No data leaves AWS.

## Compliance Requirements (CRs)
- **CR-1:** Quality Gate and target agents use **only fake data**. Real customer data must never be used in tests.
- **CR-2:** No secrets (AWS keys, tokens) in code, test files, reports or logs. Use the SSO profile.
- **CR-3:** CloudWatch log retention is set to a short period, so logs do not pile up cost.

## Open Questions
- None.
