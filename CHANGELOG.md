# Changelog

## 0.1.0 (2026-12-14)

First version.

- LangGraph StateGraph: load_inputs, fingerprint, classify, attribute, draft_reports, human_review, finalize, report, with conditional routing for green runs, runs with nothing to attribute and runs with nothing to review.
- JUnit XML reader (nested suites, failure, error, skipped, flakyFailure/flakyError, rerun counts; native and pytest tracebacks) and a JSON or YAML context bundle with run, environment, commits, history, owners and logs.
- Failure fingerprints from the exception type, a normalised message and the innermost application frame; clusters of tests that share one.
- Rule-based classification (regression, flaky, environment, test_data, unknown) with confidence and evidence; commit and owning-team attribution for regressions.
- Draft bug reports, quarantine requests and infra tickets, reviewed at an interrupt() gate (approve, reject or edit severity, owner and title) and resumed with Command(resume=...).
- CLI: investigate, resume (for --review pause), demo, inspect, sample, graph; text, Markdown, JSON and GitHub job summary output; exit codes 0, 1, 2, 3.
- Optional chat-model rewording of draft summaries through the [openai] extra or LangChain's init_chat_model.
- A made-up sample run with eight planted problems and decoys.
- In-browser demo on GitHub Pages: a JavaScript port checked against the Python graph by parity tests.
