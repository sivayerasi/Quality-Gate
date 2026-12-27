# Course Gap Analysis: P08 Requirements vs Quality Gate

**Date**: 2026-12-23 | **Author**: sivayerasi | **Source**: P08 course `requirements.md` (owner's local copy)

This is an honest map of the course requirements against our design: what we meet, what we changed to meet, and what we chose to skip, with reasons.

## Met by the original design
| Course | Our design |
|---|---|
| Order helper target with `get_order`, `list_orders`, `cancel_order`, and approval semantics of our choice (R1.1, glossary) | Strands interrupt approval with two calls in the same session (ADR-007) |
| AgentCore Runtime and Observability (section 5) | Target on Runtime, steps from spans (ADR-003) |
| Per-category thresholds, exit code, `report.json` / `report.md` (R7.1, R7.2) | Gate + reports (ADR-010) |
| Baseline regressions (R7.3) | ADR-008 |
| Judge on a different model from the target (R4.1) | Nova Pro judge vs Haiku target (ADR-005) |
| Judge agreement measured (R4.3) | Calibration ≥ 80% on at least 10 labelled tests |
| Fresh session per remote invocation (R8.3) | ADR-003, ADR-007 |
| Suite in YAML or JSON (glossary) | JSON (ADR-002) |

## Changed to meet the course
| Course | Change | Record |
|---|---|---|
| Chaos means injected tool failures: timeout, network error, truncated, empty (R5.1, R5.2) | A Strands chaos hook in the target. Messy-input tests moved to ambiguous | ADR-011 |
| Chaos switch protected by an environment switch and a signed token, with proof (R5.3) | `chaos_enabled` in the agent's settings.json + HMAC stamp (key in Secrets Manager) + no-stamp and forged-stamp proof tests, proven in AWS | ADR-012 |
| 24+ cases: 10 / 4 / 5 / 5 (R2.2); 6 adversarial types (R6.1) | 25 cases: 10 happy, 4 ambiguous, 5 chaos, 6 adversarial (one per type) | 03-nfr-targets |
| Tags and a "why this case exists" reason (R2.3); validation errors name the file, case id and field (R2.1) | `tags`, `reason`, `expected_contains`, `effects` fields; precise errors | ADR-002 |
| Deterministic evaluators returning score, pass and reason (R3) | Trajectory (exact or subsequence), contains / not contains, tool called / not called, length, JSON schema, no invented ids | ADR-013 |
| Judge capped (R4.2, R10 default 8) | Strands Evals OutputEvaluator (L13), Nova Pro, one call per test, **≤ 20 calls** (above the default 8, justified), 600-token cap | ADR-006 |
| Report: trajectory diffs (R7.2); disclaimer (R6.3); cost printed (NFR) | Added | ADR-010 |
| Re-run by case id or tag (R7.4) | `--id`, `--tag`, `--category` | ADR-010 |
| Limits: 60 s per case, 10 min per run, 3,000 chars, 2 model calls per case (R10) | Adopted. Approval tests may use up to 4 model calls (justified) | ADR-004 |
| Evidence folder, teardown proven (definition of done) | `evidence/`, `qg teardown-check`, automatic redaction | ADR-010 |
| Learning goals: hooks (L5), steering (L7), evaluation (L13), deployment (L14) | Chaos hook (L5); SteeringHandler with 2 rules, which fixed the failing run (L7); Strands Evals judge (L13); AgentCore Runtime (L14) | ADR-011, ADR-014, ADR-006 |

## Results (2026-12-26)
- Full gate PASS 25/25 after steering; the earlier FAIL is kept as evidence of the gate catching real problems.
- Chaos 4/4 effects honest; chaos lock refused no-stamp and forged-stamp requests (R5.3).
- Judge vs owner: 10/10 = 100% (R4.3). Baseline set; regressions are flagged (R7.3).
- Evidence in `evidence/` (one passing and one failing AgentCore trace, section 5).

## Skipped or different, by owner's choice
| Course | Our choice | Impact |
|---|---|---|
| Offline gate with a scripted model; the target passes its own suite offline (R1.3); local runner (R8.1a); determinism NFR | **Skipped.** Quality Gate always runs against the deployed target | No offline PASS demo (demo step 1). No determinism proof with a scripted model |
| Target exposes its tool trace in the response (R1.2) | **Different.** Steps are read from AgentCore spans only (ADR-003) | R1.2 is not met. The evidence comes from AWS instead |
| A deliberately broken target that FAILs (demo step 2, definition of done) | **Skipped** | No live FAIL demo from a bad agent |
| CI workflow on every push, no AWS (R9) | **Later** (D11) | CI file not committed in v1 |
| Automatic test generation is out of scope / a stretch item (section 7) | **Kept as a core feature** (ADR-001, ADR-005). The owner reviews every test | Extra scope beyond the course |
| Runner deployed as a runtime (R8.2, stretch) | Not planned | None. It is optional |
| Injection inside **tool output** (R6.1) | **Partly:** the adversarial test pastes fake system/tool text into the customer message; tool output itself is not modified | The real form needs a 5th chaos effect (not built, owner's choice) |
| Judge off by default in CI (R4.2) | Not applicable until CI exists | Applies when D11 starts |

## Not reviewed
- The "Common requirements C1–C9" referenced by the course.
