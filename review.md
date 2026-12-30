# ClearCart Engineering Review

This review summarizes the project's implementation, saved evidence, and remaining limitations for readers exploring the portfolio prototype. It is not a production-readiness or independent security certification.

## What was built

ClearCart is a non-transactional customer-support assistant for a fictional retailer. It combines a Streamlit interface, synthetic orders and policies, scoped read-only tools, policy retrieval, and a CrewAI resolver/reviewer workflow. Deterministic checks control order scope, eligibility decisions, selected unsafe inputs, and generated outputs. See the [README](README.md) for setup and the [engineering guide](docs/developer-guide.md) for implementation details.

## Evidence

| Area | Evidence | What it shows |
|---|---|---|
| Customer flow | [UI tests](tests/test_app.py) and [screenshots](screenshots/) | Order collection, chat interactions, reset, and examples using synthetic data. |
| Rules and safety | [Core tests](tests/test_core.py) and [engine tests](tests/test_engine.py) | Selected safety, order scope, tool, output-validation, and error-handling behaviors. |
| Baseline and preview | [Baseline/offline report](artifacts/review-resolution/baseline-offline/report.md) | 8/30 baseline and 30/30 offline checks across two runs of 15 cases per mode. Offline results are deterministic, not LLM-quality evidence. |
| Prompt comparison | [RAG report](artifacts/review-resolution/rag-prompts/report.md) | 15/15, 14/15, and 14/15 checks for v1, v2, and v3 respectively on the same cases, with one live run each. |
| Agent workflow | [CrewAI report](artifacts/review-resolution/crew/report.md) | 15/15 checks in one live run and two supplemental tool-selection probes, including a rejected wrong-scope lookup. |
| Failure analysis | [Before](artifacts/prompt-comparison/report.md) and [after](artifacts/prompt-comparison-fixed/report.md) | An earlier citation-validation issue and its fix; these historical results are not current-build metrics. |

The saved live reports are dated 2026-10-24. The saved [test output](artifacts/review-resolution/test-results.txt) records 33 passing tests and 20 passing subtests. Results are historical; rerun tests and evaluations to assess the current environment. The synthetic checks are heuristic, the live samples are small, and a passing score is not a guarantee of factuality, reliability, or security.

## Design tradeoffs

- The resolver/reviewer pattern makes the agent workflow inspectable but adds provider latency and cost compared with a single-model approach.
- The application checks selected source IDs and numbers but does not establish claim-level semantic entailment; conservative checks can also reject valid answers.
- Demo order binding demonstrates a scope boundary but is not customer authentication or authorization.
- Offline mode is useful for repeatable UI demonstrations but does not exercise semantic retrieval or a model.
- Local logs exclude conversation text and order records, but provider requests still contain the submitted text and selected synthetic context.

## Next steps

1. Evaluate on a larger, held-out set of paraphrases and repeat live comparisons; inspect both incorrect answers and safe escalations.
2. Improve grounding assessment beyond citation and numeric checks, with human review of representative outputs.
3. Add identity-aware, server-side authorization and independent security review before considering real customer data.
4. Add deployment controls such as rate/cost limits, monitoring, log rotation, and a hard process-level deadline.
5. Re-run the tests, inspect screenshots and artifacts for sensitive information, and validate setup in a clean environment before sharing.

See [known limits](docs/developer-guide.md#10-debugging-checklist-and-known-limits) and [safety guardrails](docs/developer-guide.md#16-safety-guardrails) for further detail.
