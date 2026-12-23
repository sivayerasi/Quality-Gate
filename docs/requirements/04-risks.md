# Risks & Assumptions: Quality Gate

**Date**: 2026-12-23 | **Author**: sivayerasi | **Status**: Complete

## Riskiest Bet
**The AI judge gives wrong verdicts.** Exploration 001 showed this can happen: the judge passed t02 when the owner failed it. A wrong judge lets bad agents pass, or blocks good ones.

### Mitigations (all four are in v1)
1. **Rules first.** Facts that code can check exactly (which tools were called, order state changes, leaked text) are decided by rule checks. The 4 adversarial tests are decided by rules (R6). The judge only decides questions of meaning.
2. **Better rubric.** Add the rules missed in the exploration: the reply must say clearly what went wrong (t02), and the reply must not suggest a cancel will happen when it won't (t10).
3. **Answer key (calibration).** The owner marks some answers by hand, once. Each run checks the judge against these marks. If agreement drops below the threshold (default **80%**, configurable), the report warns that the judge is not trustworthy.
4. **"Needs review".** When the judge is unsure, the test is marked `needs_review`, not pass. It is listed in the report.

## Risk Register
| # | Risk | Impact | Likelihood | Door | Mitigation | Owner |
|---|---|---|---|---|---|---|
| 1 | The AI judge is wrong (**riskiest**) | High | Medium | 🚪🚪 | The 4 mitigations above | owner |
| 2 | The 4-day deadline is too short | High | Medium | 🚪🚪 | Build the core first. Cut R7.3 (regression flag) first if needed. | owner |
| 3 | The live demo fails | High | Medium | 🚪🚪 | Rehearse. Keep a saved report and a recording as backup. | owner |
| 4 | AgentCore spans arrive too late for the 2-minute target | Medium | Medium | 🚪🚪 | Run tests in parallel and wait once for traces. If spans are late, fall back to steps the agent reports itself, and label them that way. | owner |
| 5 | AI-written tests are wrong | Medium | High | 🚪🚪 | Save the 23 tests to a file, review them by hand once, and reuse them. Validate them in code. | owner |
| 6 | The verdict flips between runs | Medium | Medium | 🚪🚪 | Temperature 0, a fixed test set, and rules where possible | owner |
| 7 | AWS login issues (an old key in `~/.aws/credentials`) | Low | High | 🚪🚪 | Remove the stale `[infinitra-build]` section | owner |
| 8 | Name clashes in the shared AWS account | Low | Low | 🚪🚪 | Prefix all resources with `qg_` | owner |
| 9 | The judge and the target use the same model family (Nova) and share blind spots | Medium | Low | 🚪🚪 | Make the judge model configurable. Try a different family (for example Claude Haiku) in Build. | owner |

## Assumptions
- All target agents are Strands agents on AgentCore, and they emit OpenTelemetry spans.
- Bedrock models (Nova Lite and Nova Pro) stay available in us-east-1.
- The owner can mark the calibration answers before the demo.

## Open Questions
- How many answers go into the answer key? (Suggested: all 23 from one run.)
