# failsleuth

[![PyPI](https://img.shields.io/pypi/v/failsleuth)](https://pypi.org/project/failsleuth/)
[![CI](https://github.com/shaikbasha1437/failsleuth/actions/workflows/ci.yml/badge.svg)](https://github.com/shaikbasha1437/failsleuth/actions/workflows/ci.yml)
[![Demo](https://img.shields.io/badge/demo-in%20your%20browser-46c9b4)](https://shaikbasha1437.github.io/failsleuth/)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue)](https://github.com/shaikbasha1437/failsleuth/blob/main/LICENSE)

A test failure investigator built on [LangGraph](https://github.com/langchain-ai/langgraph). Give it the JUnit XML from a red CI run, plus whatever context you have (job logs, the commits in the run, recent pass/fail history per test, a code owners map, the state of the runner's services), and it works out what actually went wrong. It groups failures that share a root cause, decides whether each group is a regression, a flaky test, an environment problem, bad test data or unknown, names the commit and team behind each regression, and drafts the bug reports, quarantine requests and infra tickets. Drafts wait at a review gate where a person approves, rejects or edits them before anything is marked ready to file.

The analysis is rule-based and deterministic, so it runs offline in tests, CI and the demo with no API key. A chat model can optionally reword the draft summaries; it never decides anything.

**[Try the demo](https://shaikbasha1437.github.io/failsleuth/)**: a JavaScript port of the same graph, including the review gate, running entirely in your browser.

## Quick start

```sh
pip install failsleuth
failsleuth sample                      # writes failsleuth-sample/ with made-up data
failsleuth investigate failsleuth-sample/junit/unit.xml failsleuth-sample/junit/integration.xml \
  failsleuth-sample/junit/e2e.xml -c failsleuth-sample/context.json \
  --decisions failsleuth-sample/decisions.json
```

`failsleuth demo` runs the same thing without writing any files. failsleuth needs Python 3.11 or newer, because LangGraph 1.x does.

Optional extra, to let an OpenAI chat model reword the drafts:

```sh
pip install "failsleuth[openai]"
```

To install from the repository instead: `pip install "failsleuth @ git+https://github.com/shaikbasha1437/failsleuth.git"`.

The sample is a made-up shop API test run (three JUnit reports, 60 tests, hosts under `example.com`) with problems planted on purpose, listed [below](#the-bundled-sample). Its `decisions.json` holds a reviewer's answers for the drafts. The run prints:

<!-- sample-output:start -->
```text
failsleuth 0.1.0
Run 4812: shop-api CI, branch main, commit c41d7e0
Reports: unit.xml, integration.xml, e2e.xml; context bundle: yes
Tests: 60 total, 37 passed, 11 failed, 9 errors, 2 skipped, 1 passed on retry
Clusters: 8 (2 regression, 2 flaky, 2 environment, 1 test_data, 1 unknown) covering 21 tests

Clusters
  C01 regression 0.90, 4 tests: TypeError at src/shop/pricing/discounts.py:apply_percentage
      unsupported operand type(s) for *: 'decimal.Decimal' and 'float'
      fingerprint c6abe446
      suspect: 9f3c2e1 by dev-alice "Apply percentage discounts with float factors" (score 4, team-pricing)
      other candidates: 3e8a1c4 by dev-dana (score 2)
      - newly failing: every test passed its last 10 runs
      - commit 9f3c2e1 by dev-alice touched the failing stack or test files
      tests: tests/pricing/test_discounts.py::test_percentage_discount, tests/pricing/test_discounts.py::test_stacked_discounts, tests/checkout/test_totals.py::test_order_total_with_coupon, tests/api/test_cart_api.py::test_cart_summary_discount
  C02 regression 0.90, 2 tests: TimeoutError at src/shop/events/bus.py:wait_for
      timed out after <n>s waiting for 'refund.issued'
      fingerprint 0735c593
      suspect: 7d2b5f0 by dev-bob "Emit refund events after the transaction commits" (score 2, team-payments)
      - newly failing: every test passed its last 10 runs
      - commit 7d2b5f0 by dev-bob touched the failing stack or test files
      - also matches the timeout signature, but the history was green until a commit touched it
      tests: tests/refunds/test_refunds.py::test_full_refund_emits_event, tests/refunds/test_refunds.py::test_partial_refund_emits_event
  C03 flaky 0.80, 1 test: TimeoutError at src/shop/events/bus.py:wait_for
      timed out after <n>s waiting for 'order.shipped'
      fingerprint 3fb923bb
      - tests/events/test_notifications.py::test_shipped_notification_sent: intermittent history PPFPPPFPPF (3 of 10 earlier runs failed)
      tests: tests/events/test_notifications.py::test_shipped_notification_sent
  C04 unknown 0.30, 1 test: AssertionError at tests/i18n/test_locale.py:test_default_currency
      assert 'EUR' == 'USD'
      fingerprint 9ebf782e
      - no environment, test-data or timing signature, no flaky history, and no recent commit touches the stack
      - newly failing: the history was green
      tests: tests/i18n/test_locale.py::test_default_currency
  C05 environment 0.90, 6 tests: ConnectionError at <lib>/redis/connection.py:connect
      Error <n> connecting to <ip>. Connection refused.
      fingerprint f6fb2b3e
      - matches the connection refused signature
      - environment reports redis: down
      - 6 tests in 3 files share fingerprint f6fb2b3e
      tests: tests/cart/test_cart_cache.py::test_cache_hit, tests/cart/test_cart_cache.py::test_cache_miss_loads_db, tests/cart/test_cart_cache.py::test_cache_invalidated_on_update, tests/sessions/test_sessions.py::test_session_roundtrip and 2 more
  C06 test_data 0.85, 3 tests: IntegrityError at <lib>/sqlalchemy/engine/default.py:do_execute
      (psycopg.errors.UniqueViolation) duplicate key value violates unique constraint "customers_email_key"
      fingerprint bfb68455
      suspect: 5b6d8a3 by dev-carol "Share one customer fixture across signup and loyalty tests" (score 3, team-qa)
      - matches the unique constraint signature
      - 3 tests in 2 files share fingerprint bfb68455
      tests: tests/customers/test_signup.py::test_signup_sends_welcome, tests/customers/test_signup.py::test_signup_creates_loyalty_account, tests/loyalty/test_enroll.py::test_enroll_existing_customer
  C07 flaky 0.75, 1 test: AssertionError at tests/api/test_rate_limit.py:test_burst_window
      expected <n> after <n> requests, got <n>
      fingerprint 8395177e
      - tests/api/test_rate_limit.py::test_burst_window: passed on retry after 1 failed attempt
      tests: tests/api/test_rate_limit.py::test_burst_window
  C08 environment 0.90, 3 tests: Error at <lib>/playwright/_impl/_connection.py:wrap_api_call
      BrowserType.launch: Executable doesn't exist at /home/runner/.cache/ms-playwright/chromium-<n>/chrome-linux/chrome
      fingerprint 458db8ba
      - matches the missing browser signature
      - environment reports chromium: missing
      - 3 tests in 2 files share fingerprint 458db8ba
      tests: tests/e2e/test_checkout_flow.py::test_guest_checkout, tests/e2e/test_checkout_flow.py::test_saved_card_checkout, tests/e2e/test_account.py::test_login_page_renders

Drafts (nothing is filed; these are drafts for a person to file)
  D01 bug [high] owner team-pricing: ready to file (approved by decisions file)
      TypeError in apply_percentage after 9f3c2e1
      4 tests started failing with TypeError: unsupported operand type(s) for *: 'decimal.Decimal' and 'float'. The stack ends in src/shop/pricing/discounts.py:apply_percentage. Commit 9f3c2e1 by dev-alice ("Apply percentage discounts with float factors") changed src/shop/pricing/discounts.py, which is in the failing stack or test files.
      next: Fix or revert 9f3c2e1, then rerun the affected tests.
      repro: pytest "tests/pricing/test_discounts.py::test_percentage_discount"; pytest "tests/pricing/test_discounts.py::test_stacked_discounts"; pytest "tests/checkout/test_totals.py::test_order_total_with_coupon"; git checkout 9f3c2e1~1 and rerun: the tests should pass before 9f3c2e1
  D02 bug [high] owner team-payments: ready to file (edited by decisions file)
      TimeoutError in wait_for after 7d2b5f0
      2 tests started failing with TimeoutError: timed out after 2.5s waiting for 'refund.issued'. The stack ends in src/shop/events/bus.py:wait_for. Commit 7d2b5f0 by dev-bob ("Emit refund events after the transaction commits") changed tests/refunds/test_refunds.py, which is in the failing stack or test files.
      next: Fix or revert 7d2b5f0, then rerun the affected tests.
      repro: pytest "tests/refunds/test_refunds.py::test_full_refund_emits_event"; pytest "tests/refunds/test_refunds.py::test_partial_refund_emits_event"; git checkout 7d2b5f0~1 and rerun: the tests should pass before 7d2b5f0
      changes: severity medium -> high
      note: refund events feed the ledger
  D03 quarantine [low] owner team-platform: ready to file (known flaky; no review needed)
      Quarantine flaky test test_shipped_notification_sent
      1 test failed intermittently in earlier runs (TimeoutError: timed out after 2.0s waiting for 'order.shipped'). Quarantine keeps the pipeline green while the owner fixes it; do not delete the test.
      next: Mark it flaky or move it to the quarantine job, and open a fix ticket for team-platform.
      repro: pytest "tests/events/test_notifications.py::test_shipped_notification_sent"; rerun it 20 times in a loop to measure the flake rate
  D04 investigate [low] owner team-web: ready to file (edited by decisions file)
      Investigate AssertionError in test_default_currency
      1 test fails with AssertionError: assert 'EUR' == 'USD'. No rule matched, so this needs a person to look at it.
      next: Read the failure and assign an owner.
      repro: pytest "tests/i18n/test_locale.py::test_default_currency"
      changes: owner unowned -> team-web
      note: locale defaults belong to the web team
  D05 infra_ticket [high] owner team-ci-infra: ready to file (approved by decisions file)
      CI environment: connection refused (redis)
      6 tests in 3 files fail with ConnectionError: Error 111 connecting to 127.0.0.1:6379. Connection refused. This is a connection refused on the CI runner runner-07.ci.example.com, not a product bug. The environment reports redis: down.
      next: Restore redis on the runner and rerun the job; no code change is needed.
      repro: pytest "tests/cart/test_cart_cache.py::test_cache_hit"; pytest "tests/cart/test_cart_cache.py::test_cache_miss_loads_db"; pytest "tests/cart/test_cart_cache.py::test_cache_invalidated_on_update"; check redis on runner-07.ci.example.com before rerunning
  D06 bug [medium] owner team-qa: ready to file (approved by decisions file)
      Test data collision: unique constraint in make_customer
      3 tests fail with IntegrityError: (psycopg.errors.UniqueViolation) duplicate key value violates unique constraint "customers_email_key". The unique constraint points at shared or colliding test data, not product code. Commit 5b6d8a3 by dev-carol ("Share one customer fixture across signup and loyalty tests") changed tests/fixtures/customers.py.
      next: Give each test its own data (unique values per test, or a rollback per test), then rerun them together.
      repro: pytest "tests/customers/test_signup.py::test_signup_sends_welcome"; pytest "tests/customers/test_signup.py::test_signup_creates_loyalty_account"; pytest "tests/loyalty/test_enroll.py::test_enroll_existing_customer"; run these tests in one session to reproduce the collision; alone each one may pass
  D07 quarantine [low] owner team-api: rejected by decisions file
      Quarantine flaky test test_burst_window
      1 test passed on retry (AssertionError: expected 429 after 20 requests, got 200). Quarantine keeps the pipeline green while the owner fixes it; do not delete the test.
      next: Mark it flaky or move it to the quarantine job, and open a fix ticket for team-api.
      repro: pytest "tests/api/test_rate_limit.py::test_burst_window"; rerun it 20 times in a loop to measure the flake rate
      note: stable for weeks; fix the rate-limit window instead
  D08 infra_ticket [medium] owner team-ci-infra: ready to file (approved by decisions file)
      CI environment: missing browser (chromium)
      3 tests in 2 files fail with Error: BrowserType.launch: Executable doesn't exist at /home/runner/.cache/ms-playwright/chromium-1140/chrome-linux/chrome. This is a missing browser on the CI runner runner-07.ci.example.com, not a product bug. The environment reports chromium: missing.
      next: Restore chromium on the runner and rerun the job; no code change is needed.
      repro: pytest "tests/e2e/test_checkout_flow.py::test_guest_checkout"; pytest "tests/e2e/test_checkout_flow.py::test_saved_card_checkout"; pytest "tests/e2e/test_account.py::test_login_page_renders"; check chromium on runner-07.ci.example.com before rerunning

FAIL: 20 failing tests in 8 clusters; 8 drafts, 7 ready to file, 1 rejected (0 waiting for review)
```
<!-- sample-output:end -->

The exit status is 1 because tests failed. The 8 clusters are the 8 planted problems, and none of the decoys is blamed. Without the decisions file, 7 of the 8 drafts wait for review; the quarantine request for the test with an intermittent history is the only one the policy files by itself.

## The graph

`failsleuth graph` prints the workflow as Mermaid, straight from LangGraph's `get_graph().draw_mermaid()`:

<!-- graph:start -->
```mermaid
---
config:
  flowchart:
    curve: linear
---
graph TD;
	__start__([<p>__start__</p>]):::first
	load_inputs(load_inputs)
	fingerprint(fingerprint)
	classify(classify)
	attribute(attribute)
	draft_reports(draft_reports)
	human_review(human_review)
	finalize(finalize)
	report(report)
	__end__([<p>__end__</p>]):::last
	__start__ --> load_inputs;
	attribute --> draft_reports;
	classify -.-> attribute;
	classify -.-> draft_reports;
	draft_reports -.-> finalize;
	draft_reports -.-> human_review;
	finalize --> report;
	fingerprint -.-> classify;
	fingerprint -.-> report;
	human_review --> finalize;
	load_inputs --> fingerprint;
	report --> __end__;
	classDef default fill:#f2f0ff,line-height:1.2
	classDef first fill-opacity:0
	classDef last fill:#bfb6fc
```
<!-- graph:end -->

| Node | What it does |
| --- | --- |
| `load_inputs` | Parses the JUnit files and the context bundle, validates them, and attaches each test's log, job log and history. A JUnit file alone works too, with less to go on. |
| `fingerprint` | Builds a fingerprint for each failing test from the exception type, the message with volatile parts removed (timestamps, UUIDs, temp paths, hex ids, addresses, ports, numbers) and the innermost application frame, then clusters tests that share one. |
| `classify` | Labels each cluster with a confidence and the evidence behind it (rules below). Skipped when nothing failed. |
| `attribute` | Scores the run's commits against each regression or test data cluster and picks a suspect and an owning team. Runs only when there is such a cluster and the context lists commits. |
| `draft_reports` | Writes one draft per cluster: a bug, a quarantine request, an infra ticket or an "investigate" note. |
| `human_review` | Runs when there are decisions to apply or drafts waiting. Applies the decisions file, then calls LangGraph's `interrupt()` for what is left when a reviewer is attached. |
| `finalize` | Turns approved drafts into `ready_to_file`, rejected ones into `rejected`, and leaves undecided ones as `draft`. |
| `report` | Counts, status and everything the reports need. |

## How failures are classified

The rules run in this order, and the first match wins:

| Class | When | Confidence |
| --- | --- | --- |
| environment | The failure, its captured output or its log shows connection refused, DNS failures, out of memory, a full disk, a missing browser or driver, a 503 or a reset connection; or the job log shows a job timeout | 0.90 when a service the context marks as down or missing is named, otherwise 0.75 |
| test_data | Unique constraint and integrity errors, missing fixtures, `DoesNotExist`, missing seed data | 0.85 |
| flaky | The test passed on retry, or its history has failures between passes | 0.90 for both, 0.80 for an intermittent history, 0.75 for a retry |
| regression | A commit in the run touches a file in the failing stack or a failing test file | 0.90 after a green history, 0.70 if the test was already failing, 0.65 with no or short history |
| flaky | A timing failure (a timeout or a wait) and nothing else to go on | 0.50 |
| unknown | Anything else | 0.30 |

A history counts as green after `--history-min` (default 3) passing runs. For attribution, a commit scores 3 for each file it changes in the failing stack (other than test files), 2 for each failing test file and 1 for a file in the same directory. The suspect is the best-scoring commit with a direct hit; a commit that only changes neighbouring files is listed as a candidate but never blamed. The owning team is the longest matching prefix in `owners`.

## Drafts and the review gate

| Class | Draft | Severity |
| --- | --- | --- |
| regression | bug | high for 3 or more tests, otherwise medium |
| test_data | bug | medium |
| environment | infra ticket | high for 5 or more tests, otherwise medium |
| flaky | quarantine request | low |
| unknown | investigate | low |

Every draft waits for review except a quarantine request for tests that were already intermittent. Review it:

| How | Option |
| --- | --- |
| Answer on the terminal: the graph pauses at `human_review` | `--review interactive` |
| Answer up front, for CI | `--decisions decisions.json` |
| Save the paused run and answer later | `--review pause --state review.json`, then `failsleuth resume review.json --approve D01,D02 --reject D03` (or `--approve-all`, `--reject-all`, `--decisions`) |
| Keep this run's answers | `--save-decisions decisions.json` |

A decisions file maps draft ids to `approve`, `reject` or an edit of the severity, owner or title:

```json
{"decisions": {"D01": "approve", "D02": {"decision": "edit", "severity": "high", "note": "feeds the ledger"}, "D07": "reject"}}
```

An edited draft is ready to file and records what changed. Drafts still undecided at the end stay as drafts.

## Inputs

JUnit XML from pytest, Maven Surefire, Gradle, Jest, Playwright and other tools that write the common format: `testsuites` or `testsuite` roots, nested suites, `failure`, `error` and `skipped`, and Surefire's `flakyFailure`/`flakyError` (passed on retry) and `rerunFailure`/`rerunError`. Tracebacks in Python's native format and pytest's short format are read for stack frames. DOCTYPEs are refused.

The context bundle is JSON or YAML. Every key is optional:

```json
{
  "run": {"id": "4812", "pipeline": "shop-api CI", "branch": "main", "commit": "c41d7e0", "url": "https://ci.example.com/shop-api/runs/4812"},
  "environment": {"runner": "runner-07.ci.example.com", "owner": "team-ci-infra",
                  "services": {"postgres": "up", "redis": "down", "chromium": "missing"}},
  "commits": [{"sha": "7d2b5f0", "author": "dev-bob", "message": "Emit refund events after the commit",
               "files": ["src/shop/refunds/service.py", "tests/refunds/test_refunds.py"]}],
  "history": {"tests/refunds/test_refunds.py::test_full_refund_emits_event": "PPPPPPPPPP"},
  "owners": {"src/shop/refunds/": "team-payments", "tests/refunds/": "team-payments"},
  "logs": {"tests/events/test_notifications.py::test_shipped_notification_sent": "worker picked up the event after 2.4s",
           "job:integration": "redis:7 failed its health check"}
}
```

Test ids are `file::name` (or `file::Class::name`), built from the `file` attribute or the classname. Histories are oldest first, as a string of `P`, `F` and `S` or a list of `pass`, `fail` and `skip`. Commits are newest first. Logs are keyed by test id, or by `job:<suite name>` for a whole job.

## Using a real model

```sh
# set OPENAI_API_KEY in your environment first; the provider's own client reads it, failsleuth never does
failsleuth investigate reports/*.xml -c context.json --model openai:gpt-4o-mini
```

Other providers work through LangChain's `init_chat_model` when `langchain` and the provider package are installed. The model sees one draft at a time and may only reword its summary; classes, suspects, owners and severity stay rule-based, and the rule summary is kept next to the reworded one. A reply that is not valid JSON, or an error, keeps the rule summary. The model path is tested with LangChain's fake chat model only.

## Python API

```python
from failsleuth import investigate
from failsleuth.report import render_markdown

report = investigate(
    ["reports/unit.xml", "reports/e2e.xml"], "context.json",
    decisions={"D01": "approve"},
    reviewer=lambda payload: {d["draft"]: "approve" for d in payload["pending"]},
)
print(report["summary"])
print(render_markdown(report))
```

JUnit inputs can be paths or `{"name": ..., "xml": ...}` dicts, and the context a path or a dict. `reviewer` is called with the interrupt payload and returns decisions. To drive the graph yourself, compile it with a checkpointer and resume with `Command`:

```python
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command
from failsleuth import build_graph
from failsleuth.graph import initial_state, options_with_defaults

graph = build_graph(checkpointer=InMemorySaver())
config = {"configurable": {"thread_id": "run-4812"}}
state = initial_state({"junit": ["reports/unit.xml"], "context": None}, options_with_defaults({"review": "interrupt"}))
paused = graph.invoke(state, config)
pending = paused["__interrupt__"][0].value["pending"]
done = graph.invoke(Command(resume={"decisions": {"D01": "approve"}}), config)
report = done["report"]
```

Wrap the answer as `{"decisions": {...}}`, because LangGraph reads a bare dict passed to `resume` as a map of interrupt ids.

## Commands, reports and exit codes

| Command | Does |
| --- | --- |
| `failsleuth investigate JUNIT... [-c CONTEXT]` | the full investigation |
| `failsleuth resume STATE` | answers a run saved with `--review pause` |
| `failsleuth demo` | runs the bundled sample (`--no-decisions`, `--approve-all`, `--reject-all`) |
| `failsleuth inspect [JUNIT...]` | parsed tests and fingerprint clusters only, no drafts |
| `failsleuth sample [-o DIR]` | writes the sample files |
| `failsleuth graph` | prints the graph as Mermaid |

Reports: `-f text` (default), `-f markdown` or `--markdown PATH`, `-f json` or `--json PATH` (everything: tests, clusters with evidence and candidates, drafts, the review log, warnings), and `-f github` or `--github-summary "$GITHUB_STEP_SUMMARY"` for a compact job summary (appended).

| Exit | Meaning |
| --- | --- |
| 0 | green, or nothing that `--fail-on` counts |
| 1 | failing tests (`--fail-on any`, the default), regressions only (`--fail-on regression`), never with `--fail-on never` |
| 2 | bad input or options |
| 3 | paused for review (`--review pause`) |

[examples/github-actions.yml](https://github.com/shaikbasha1437/failsleuth/blob/main/examples/github-actions.yml) runs it after a failed test job and puts the summary in the job page.

## The bundled sample

`failsleuth sample` writes `junit/unit.xml`, `junit/integration.xml`, `junit/e2e.xml`, `context.json`, `decisions.json` and `expected.json` from [src/failsleuth/sample.py](https://github.com/shaikbasha1437/failsleuth/blob/main/src/failsleuth/sample.py). 60 tests: 37 pass, 11 fail, 9 error, 2 are skipped and 1 passes on retry. Planted:

1. **Float discount math** (regression, blamed on 9f3c2e1, 4 tests): commit 9f3c2e1 multiplies a Decimal by a float in apply_percentage; four tests in three files fail in that frame.
2. **Refund event never emitted** (regression, blamed on 7d2b5f0, 2 tests): commit 7d2b5f0 moved the refund event after the commit and edited these tests; they now time out waiting for it.
3. **Slow notification worker** (flaky, 1 test): a timing test with an intermittent history (PPFPPPFPPF).
4. **Locale default** (unknown, 1 test): newly failing, but no rule and no recent commit explains it; it goes to a person.
5. **Redis is down** (environment, 6 tests): the redis service container is down; six tests in three files get connection refused.
6. **Shared customer email** (test_data, blamed on 5b6d8a3, 3 tests): commit 5b6d8a3 made three tests share one fixture customer, so the second insert hits the unique email constraint.
7. **Rate-limit window** (flaky, 1 test): failed once and passed on retry; its history was green, so the quarantine waits for review.
8. **Chromium not installed** (environment, 3 tests): the e2e job skipped the browser download, so Playwright cannot launch Chromium.

Decoys:

- The refund and shipping-notification timeouts look alike (same exception, same wait_for frame) but stay in separate clusters: one is a regression, the other is flaky.
- Commit a41c9e2 (dev-erin) touches only docs, the README and the admin report export, and is never a candidate.
- Commit 3e8a1c4 (dev-dana) touches src/shop/pricing/currency.py, next to the discount code, and ranks below the real culprit without being blamed.
- test_retry_after_connection_refused passes; the Connection refused line in its captured output is not a failure.
- The Redis outage and the missing Chromium build are both environment problems but different outages: two clusters, two infra tickets.

Measured on this sample: 8 clusters, matching the 8 planted problems one for one, with the right class and suspect for each. `tests/test_sample.py` fails if that changes. That is one small, hand-built run, not a benchmark; real failures will have patterns these rules don't cover, so read the drafts before filing them.

## Companion projects

[flakeprobe](https://github.com/shaikbasha1437/flakeprobe) ranks flaky tests across many CI runs, which makes a good `history` source for failsleuth. [testscrub](https://github.com/shaikbasha1437/testscrub) masks secrets and personal data in logs and JUnit files, worth running before you hand CI artifacts to a chat model.

## Limitations

- The rules are deliberately simple and hand-written, not learned. Treat classes and suspects as leads, and keep a person on the review gate.
- Attribution only looks at files a commit changed. A regression caused by configuration, a dependency bump or data will come out as unknown or without a suspect.
- failsleuth only drafts. It never files tickets, quarantines tests or talks to your CI.
- In the browser demo, YAML context is not supported (paste JSON), and a JSON number is turned into text the JavaScript way. The command line is the reference.

failsleuth is not affiliated with or endorsed by LangChain, GitHub or any CI or test framework vendor.

## Development

```sh
python -m venv .venv && . .venv/bin/activate
pip install -e ".[test]"
ruff check src tests scripts && ruff format --check src tests scripts
python -m pytest --cov
python scripts/build_samples.py   # after changing the sample; regenerates docs/data.js
python scripts/build_readme.py    # regenerates the sample output and graph above
```

`tests/test_demo.py` runs `docs/failsleuth.js` under Node.js on the sample, edge cases and broken inputs, and checks that the trace, the review payload, the report and every output format match the Python graph. `tests/test_hygiene.py` scans the tree for secrets, real-looking contact data, and IPs and hostnames outside the documentation ranges.

## License

MIT
