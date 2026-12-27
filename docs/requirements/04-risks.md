# Risks & Assumptions: Quality Gate

**Date**: 2026-12-23 (updated after the course gap analysis) | **Author**: sivayerasi | **Status**: Complete

## Riskiest Bet
**The AI judge gives wrong verdicts.** Exploration 001 showed this: the judge passed t02, which the owner failed.

### Mitigations
1. **Rules first.** Six deterministic checks decide facts (ADR-013). Adversarial tests are rule-only.
2. **Better rubric** with anchored examples, plus the t02 and t10 rules.
3. **Calibration.** The judge must agree with the owner's labels on at least 10 tests, at ≥ 80% (R4.3). Result: **10/10 = 100%** (`evidence/calibration.md`).
4. **`needs_review`** for low-confidence verdicts.
5. **Batch protections** (ADR-006):
   - Skip the judge when rules already decided the test.
   - At most 3 tests per call.
   - Shuffle the order, score each test independently, and tag each answer by id.
   - Retry a broken output. If it is still broken, mark the tests `needs_review`.

## Risk Register
| # | Risk | Impact | Likelihood | Door | Mitigation | Owner |
|---|---|---|---|---|---|---|
| 1 | The AI judge is wrong (**riskiest**) | High | Medium | 🚪🚪 | The mitigations above | owner |
| 2 | The deadline is too short (2026-12-27) | High | Medium | 🚪🚪 | Core first. Cut in this order: re-run by category, steering, R7.3. | owner |
| 3 | The live demo fails | High | Medium | 🚪🚪 | Rehearse. Keep a saved report and the evidence files as backup. | owner |
| 4 | **The instructor marks down skipped course items**: offline mode, R1.2 trace in the reply, the broken target, CI, and the test generator being a stretch item | High | Medium | 🚪🚪 | Record each one honestly in `course-gap-analysis.md`, with the reason | owner |
| 5 | ~~Judge batching~~ — closed: one call per test (ADR-006 revised) | — | — | — | — | — |
| 6 | **The chaos lock is weak**: secret leaked, replayed token | High | Low | 🚪🚪 | Secret in Secrets Manager. The token is time-limited (5 min) and tied to the test. The proof test shows a normal request cannot enable chaos. | owner |
| 7 | **Steering is experimental** and its API may change (built and working on Strands 1.70) | Low | Low | 🚪🚪 | Keep it small and pin the Strands version. If it breaks, drop it. | owner |
| 8 | AgentCore spans arrive late | Medium | Medium | 🚪🚪 | Poll for up to 60 s. A missing span makes the test `error`. | owner |
| 9 | AI-written tests are wrong | Medium | High | 🚪🚪 | A saved suite that the owner reviews, validated in code | owner |
| 10 | The verdict flips between runs | Medium | Medium | 🚪🚪 | Temperature 0, a fixed suite, rules first | owner |
| 11 | Approval tests go over 2 target calls | Low | High | 🚪🚪 | Allow up to 4 for approval tests (ADR-004) | owner |
| 12 | The 10 calls/min limit is per account, not per model | Medium | Low | 🚪🚪 | A 10-minute run still fits. Check the quota in Build. | owner |
| 13 | AWS login problems (an old key in `~/.aws/credentials`) | Low | High | 🚪🚪 | Remove the stale section | owner |
| 14 | Account details leak into the public repo | Medium | Medium | 🚪🚪 | Redact automatically. Keep account-specific files gitignored. | owner |

| 15 | **Account details in copied AWS traces** (found in Build: a temporary key id was pushed) | Medium | Happened | 🚪🚪 | Redaction of key ids + final check; older sessions revoked (`docs/security-note-2026-12-27.md`) | owner |

## Assumptions
- Target agents are Strands agents on AgentCore and emit OpenTelemetry spans.
- Claude Haiku, Claude Sonnet and Nova Pro are available in us-east-1.
- The owner labels at least 10 answers for calibration before the demo.

## Open Questions
- None new.
