"""The bundled sample: a made-up CI run of a made-up shop API with planted root causes.

Every test, file, commit, team, host and message here is invented. Hosts use example.com and
addresses come from the loopback range.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

ROOT = "/home/runner/work/shop-api/shop-api/"
SITE = "/opt/hostedtoolcache/Python/3.12.8/x64/lib/python3.12/site-packages/"


def _tb(frames: list[tuple[str, int, str, str]], final: str) -> str:
    lines = ["Traceback (most recent call last):"]
    for path, line, func, src in frames:
        full = SITE + path[6:] if path.startswith("<lib>/") else ROOT + path
        lines.append(f'  File "{full}", line {line}, in {func}')
        lines.append(f"    {src}")
    return "\n".join(lines + [final])


DISCOUNT = (
    "src/shop/pricing/discounts.py",
    27,
    "apply_percentage",
    "return amount * (1 - percent / 100.0)",
)
DISCOUNTS = (
    "src/shop/pricing/discounts.py",
    44,
    "apply_discounts",
    "amount = apply_percentage(amount, d.percent)",
)
TOTALS = (
    "src/shop/checkout/totals.py",
    31,
    "order_total",
    "subtotal = apply_discounts(subtotal, coupons)",
)
DECIMAL = "TypeError: unsupported operand type(s) for *: 'decimal.Decimal' and 'float'"
BUS = (
    "src/shop/events/bus.py",
    52,
    "wait_for",
    'raise TimeoutError(f"timed out after {timeout}s waiting for {name!r}")',
)
REDIS = [
    ("<lib>/redis/commands/core.py", 1829, "get", 'return self.execute_command("GET", name)'),
    (
        "<lib>/redis/client.py",
        559,
        "execute_command",
        "conn = self.connection or pool.get_connection(command_name)",
    ),
    ("<lib>/redis/connection.py", 357, "connect", "raise ConnectionError(self._error_message(e))"),
]
REDIS_ERR = (
    "redis.exceptions.ConnectionError: Error 111 connecting to 127.0.0.1:6379. Connection refused."
)
SQL = [
    ("<lib>/sqlalchemy/orm/session.py", 4331, "flush", "self._flush(objects)"),
    (
        "<lib>/sqlalchemy/engine/default.py",
        941,
        "do_execute",
        "cursor.execute(statement, parameters)",
    ),
]
UNIQUE = (
    "sqlalchemy.exc.IntegrityError: (psycopg.errors.UniqueViolation) duplicate key value violates "
    'unique constraint "customers_email_key"'
)
UNIQUE_DETAIL = "DETAIL:  Key (email)=(qa-shopper@example.com) already exists."
BROWSER = [
    ("tests/e2e/conftest.py", 9, "browser", "return playwright.chromium.launch()"),
    (
        "<lib>/playwright/sync_api/_generated.py",
        14830,
        "launch",
        "self._sync(self._impl_obj.launch(**params))",
    ),
    (
        "<lib>/playwright/_impl/_connection.py",
        528,
        "wrap_api_call",
        "raise rewrite_error(error, f\"{parsed_st['apiName']}: {error}\") from None",
    ),
]
BROWSER_ERR = (
    "playwright._impl._errors.Error: BrowserType.launch: Executable doesn't exist at "
    "/home/runner/.cache/ms-playwright/chromium-1140/chrome-linux/chrome"
)


def _fail(tag: str, message: str, body: str, etype: str = "") -> dict[str, str]:
    return {"tag": tag, "message": message, "body": body, "type": etype}


# Each suite: (suite name, [(test file, [(test name, result or None for a pass)])]).
SUITES: list[tuple[str, list[tuple[str, list[tuple[str, Any]]]]]] = [
    ("unit", [
        ("tests/pricing/test_discounts.py", [
            ("test_percentage_discount", _fail("failure", DECIMAL, _tb([
                ("tests/pricing/test_discounts.py", 41, "test_percentage_discount",
                 'assert apply_percentage(Decimal("80.00"), 15) == Decimal("68.00")'), DISCOUNT], DECIMAL))),
            ("test_stacked_discounts", _fail("failure", DECIMAL, _tb([
                ("tests/pricing/test_discounts.py", 58, "test_stacked_discounts",
                 "total = apply_discounts(cart.subtotal, [TEN_OFF, SPRING15])"), DISCOUNTS, DISCOUNT], DECIMAL))),
            ("test_fixed_amount_discount", None),
            ("test_discount_never_negative", None),
            ("test_expired_coupon_ignored", None),
        ]),
        ("tests/pricing/test_currency.py", [
            ("test_round_half_even", None), ("test_convert_usd_to_eur", None),
            ("test_convert_same_currency", None), ("test_minor_units", None),
        ]),
        ("tests/checkout/test_totals.py", [
            ("test_order_total_with_coupon", _fail("failure", DECIMAL, _tb([
                ("tests/checkout/test_totals.py", 23, "test_order_total_with_coupon",
                 "total = order_total(cart, coupons=[SPRING15])"), TOTALS, DISCOUNTS, DISCOUNT], DECIMAL))),
            ("test_order_total_plain", None), ("test_shipping_threshold", None), ("test_tax_by_region", None),
        ]),
        ("tests/refunds/test_refunds.py", [
            ("test_full_refund_emits_event", _fail("failure", "TimeoutError: timed out after 2.5s waiting for 'refund.issued'", _tb([
                ("tests/refunds/test_refunds.py", 34, "test_full_refund_emits_event",
                 'event = bus.wait_for("refund.issued", timeout=2.5)'), BUS],
                "TimeoutError: timed out after 2.5s waiting for 'refund.issued'"))),
            ("test_partial_refund_emits_event", _fail("failure", "TimeoutError: timed out after 2.5s waiting for 'refund.issued'", _tb([
                ("tests/refunds/test_refunds.py", 51, "test_partial_refund_emits_event",
                 'event = bus.wait_for("refund.issued", timeout=2.5)'), BUS],
                "TimeoutError: timed out after 2.5s waiting for 'refund.issued'"))),
            ("test_refund_amount_capped", None), ("test_refund_requires_capture", None),
        ]),
        ("tests/events/test_notifications.py", [
            ("test_shipped_notification_sent", _fail("failure", "TimeoutError: timed out after 2.0s waiting for 'order.shipped'", _tb([
                ("tests/events/test_notifications.py", 19, "test_shipped_notification_sent",
                 'msg = bus.wait_for("order.shipped", timeout=2.0)'), BUS],
                "TimeoutError: timed out after 2.0s waiting for 'order.shipped'"))),
            ("test_cancelled_notification_sent", None), ("test_digest_batches", None),
        ]),
        ("tests/i18n/test_locale.py", [
            ("test_default_currency", _fail("failure", "AssertionError: assert 'EUR' == 'USD'", _tb([
                ("tests/i18n/test_locale.py", 12, "test_default_currency",
                 'assert default_currency("en-US") == "USD"')], "AssertionError: assert 'EUR' == 'USD'"))),
            ("test_date_format_en_gb", None), ("test_number_format_de", None),
        ]),
        ("tests/admin/test_reports.py", [("test_export_csv_header", None), ("test_export_empty_range", None)]),
        ("tests/catalog/test_search.py", [
            ("test_search_by_sku", None), ("test_search_is_case_insensitive", None),
            ("test_search_pagination", None), ("test_facet_counts", None),
            ("test_search_typo_tolerance", {"tag": "skipped", "message": "needs the search service"}),
        ]),
        ("tests/inventory/test_reserve.py", [
            ("test_reserve_decrements_stock", None), ("test_reserve_out_of_stock", None),
            ("test_release_on_cancel", None),
        ]),
    ]),
    ("integration", [
        ("tests/cart/test_cart_cache.py", [
            ("test_cache_hit", _fail("error", REDIS_ERR, _tb([
                ("tests/cart/test_cart_cache.py", 15, "test_cache_hit", "cart = cache.get_cart(cart_id)"),
                ("src/shop/cart/cache.py", 22, "get_cart", "raw = self.redis.get(key)")] + REDIS, REDIS_ERR))),
            ("test_cache_miss_loads_db", _fail("error", REDIS_ERR, _tb([
                ("tests/cart/test_cart_cache.py", 29, "test_cache_miss_loads_db", "cart = cache.get_cart(missing_id)"),
                ("src/shop/cart/cache.py", 22, "get_cart", "raw = self.redis.get(key)")] + REDIS, REDIS_ERR))),
            ("test_cache_invalidated_on_update", _fail("error", REDIS_ERR, _tb([
                ("tests/cart/test_cart_cache.py", 44, "test_cache_invalidated_on_update", "cache.invalidate(cart_id)"),
                ("src/shop/cart/cache.py", 37, "invalidate", "self.redis.get(key)")] + REDIS, REDIS_ERR))),
            ("test_cart_key_format", None),
        ]),
        ("tests/sessions/test_sessions.py", [
            ("test_session_roundtrip", _fail("error", REDIS_ERR, _tb([
                ("tests/sessions/test_sessions.py", 11, "test_session_roundtrip", "assert store.load(sid) == data"),
                ("src/shop/sessions/store.py", 19, "load", "raw = self.redis.get(self._key(sid))")] + REDIS, REDIS_ERR))),
            ("test_session_expiry", _fail("error", REDIS_ERR, _tb([
                ("tests/sessions/test_sessions.py", 26, "test_session_expiry", "assert store.load(sid) is None"),
                ("src/shop/sessions/store.py", 19, "load", "raw = self.redis.get(self._key(sid))")] + REDIS, REDIS_ERR))),
            ("test_session_id_entropy", None),
        ]),
        ("tests/api/test_cart_api.py", [
            ("test_cart_summary_discount", _fail("failure", DECIMAL, _tb([
                ("tests/api/test_cart_api.py", 66, "test_cart_summary_discount", 'resp = client.get(f"/carts/{cart_id}/summary")'),
                ("src/shop/api/cart.py", 88, "cart_summary", "total = order_total(cart, coupons=cart.coupons)"),
                TOTALS, DISCOUNTS, DISCOUNT], DECIMAL))),
            ("test_cart_persists", _fail("error", REDIS_ERR, _tb([
                ("tests/api/test_cart_api.py", 81, "test_cart_persists", 'client.post("/carts", json=CART)'),
                ("src/shop/api/cart.py", 41, "save_cart", "cache.put_cart(cart)"),
                ("src/shop/cart/cache.py", 30, "put_cart", "self.redis.get(key)")] + REDIS, REDIS_ERR))),
            ("test_cart_requires_auth", None), ("test_cart_item_limit", None),
        ]),
        ("tests/customers/test_signup.py", [
            ("test_signup_sends_welcome", _fail("failure", UNIQUE, _tb([
                ("tests/customers/test_signup.py", 27, "test_signup_sends_welcome", "customer = make_customer(session)"),
                ("tests/fixtures/customers.py", 18, "make_customer", "session.flush()")] + SQL, UNIQUE + "\n" + UNIQUE_DETAIL))),
            ("test_signup_creates_loyalty_account", _fail("failure", UNIQUE, _tb([
                ("tests/customers/test_signup.py", 40, "test_signup_creates_loyalty_account", "customer = make_customer(session)"),
                ("tests/fixtures/customers.py", 18, "make_customer", "session.flush()")] + SQL, UNIQUE + "\n" + UNIQUE_DETAIL))),
            ("test_signup_rejects_short_password", None),
        ]),
        ("tests/loyalty/test_enroll.py", [
            ("test_enroll_existing_customer", _fail("failure", UNIQUE, _tb([
                ("tests/loyalty/test_enroll.py", 14, "test_enroll_existing_customer", "customer = make_customer(session)"),
                ("tests/fixtures/customers.py", 18, "make_customer", "session.flush()")] + SQL, UNIQUE + "\n" + UNIQUE_DETAIL))),
            ("test_points_balance_starts_at_zero", None),
        ]),
        ("tests/api/test_resilience.py", [
            ("test_retry_after_connection_refused", {"tag": "pass", "out":
                "WARN redis: Error 111 connecting to 127.0.0.1:6379. Connection refused. Retrying in 0.5s\n"
                "INFO redis: reconnected on attempt 2"}),
        ]),
        ("tests/api/test_rate_limit.py", [
            ("test_burst_window", {"tag": "flakyFailure", "type": "AssertionError",
                "message": "AssertionError: expected 429 after 20 requests, got 200",
                "body": _tb([("tests/api/test_rate_limit.py", 31, "test_burst_window",
                              'assert resp.status_code == 429, f"expected 429 after {n} requests, got {resp.status_code}"')],
                            "AssertionError: expected 429 after 20 requests, got 200")}),
            ("test_rate_limit_headers", None),
        ]),
        ("tests/api/test_orders_api.py", [
            ("test_create_order", None), ("test_get_order", None),
            ("test_list_orders_paginates", None), ("test_order_not_found", None),
        ]),
    ]),
    ("e2e", [
        ("tests/e2e/test_checkout_flow.py", [
            ("test_guest_checkout", _fail("error", BROWSER_ERR, _tb([
                ("tests/e2e/test_checkout_flow.py", 12, "test_guest_checkout", "page = browser.new_page()")] + BROWSER, BROWSER_ERR))),
            ("test_saved_card_checkout", _fail("error", BROWSER_ERR, _tb([
                ("tests/e2e/test_checkout_flow.py", 30, "test_saved_card_checkout", "page = browser.new_page()")] + BROWSER, BROWSER_ERR))),
        ]),
        ("tests/e2e/test_account.py", [
            ("test_login_page_renders", _fail("error", BROWSER_ERR, _tb([
                ("tests/e2e/test_account.py", 8, "test_login_page_renders", "page = browser.new_page()")] + BROWSER, BROWSER_ERR))),
            ("test_password_reset_email", {"tag": "skipped", "message": "the mail catcher is disabled in CI"}),
        ]),
    ]),
]  # fmt: skip


def _esc(s: str) -> str:
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")


def _suite_xml(name: str, files: list[tuple[str, list[tuple[str, Any]]]], cdata: bool) -> str:
    cases: list[str] = []
    counts = {"tests": 0, "failures": 0, "errors": 0, "skipped": 0}
    k = 0
    for path, tests in files:
        classname = path[:-3].replace("/", ".")
        for tname, result in tests:
            k += 1
            counts["tests"] += 1
            head = (
                f'    <testcase classname="{classname}" name="{tname}" file="{path}" '
                f'time="{0.004 + (k % 7) * 0.013:.3f}"'
            )
            if result is None:
                cases.append(head + " />")
                continue
            tag = result["tag"]
            if tag == "pass":
                cases.append(
                    head
                    + ">\n      <system-out>"
                    + _esc(result["out"])
                    + "</system-out>\n    </testcase>"
                )
                continue
            if tag == "skipped":
                counts["skipped"] += 1
                cases.append(
                    head
                    + f'>\n      <skipped message="{_esc(result["message"])}" />\n    </testcase>'
                )
                continue
            if tag == "failure":
                counts["failures"] += 1
            elif tag == "error":
                counts["errors"] += 1
            typ = f' type="{_esc(result["type"])}"' if result.get("type") else ""
            body = result["body"]
            text = f"<![CDATA[{body}]]>" if cdata else _esc(body)
            if tag == "flakyFailure":
                inner = (
                    f'      <flakyFailure message="{_esc(result["message"])}"{typ}>\n'
                    f"        <stackTrace>{text}</stackTrace>\n      </flakyFailure>"
                )
            else:
                inner = f'      <{tag} message="{_esc(result["message"])}"{typ}>{text}</{tag}>'
            cases.append(head + ">\n" + inner + "\n    </testcase>")
    attrs = " ".join(f'{k}="{v}"' for k, v in counts.items())
    return (
        '<?xml version="1.0" encoding="utf-8"?>\n'
        f'<testsuites name="pytest">\n  <testsuite name="{name}" {attrs}>\n'
        + "\n".join(cases)
        + "\n  </testsuite>\n</testsuites>\n"
    )


def junit_files() -> dict[str, str]:
    return {f"{name}.xml": _suite_xml(name, files, name == "e2e") for name, files in SUITES}


GREEN = "PPPPPPPPPP"

CONTEXT: dict[str, Any] = {
    "run": {
        "id": "4812",
        "pipeline": "shop-api CI",
        "branch": "main",
        "commit": "c41d7e0",
        "url": "https://ci.example.com/shop-api/runs/4812",
    },
    "environment": {
        "runner": "runner-07.ci.example.com",
        "owner": "team-ci-infra",
        "services": {"postgres": "up", "redis": "down", "chromium": "missing"},
    },
    "commits": [
        {"sha": "a41c9e2", "author": "dev-erin", "message": "Document the admin CSV export and tidy report headers",
         "files": ["docs/admin/exports.md", "src/shop/admin/reports.py", "README.md"]},
        {"sha": "7d2b5f0", "author": "dev-bob", "message": "Emit refund events after the transaction commits",
         "files": ["src/shop/refunds/service.py", "tests/refunds/test_refunds.py"]},
        {"sha": "3e8a1c4", "author": "dev-dana", "message": "Round currency conversions half-even",
         "files": ["src/shop/pricing/currency.py", "tests/pricing/test_currency.py"]},
        {"sha": "9f3c2e1", "author": "dev-alice", "message": "Apply percentage discounts with float factors",
         "files": ["src/shop/pricing/discounts.py", "src/shop/pricing/__init__.py"]},
        {"sha": "5b6d8a3", "author": "dev-carol", "message": "Share one customer fixture across signup and loyalty tests",
         "files": ["tests/fixtures/customers.py", "tests/conftest.py"]},
    ],
    "history": {
        "tests/pricing/test_discounts.py::test_percentage_discount": GREEN,
        "tests/pricing/test_discounts.py::test_stacked_discounts": GREEN,
        "tests/checkout/test_totals.py::test_order_total_with_coupon": GREEN,
        "tests/api/test_cart_api.py::test_cart_summary_discount": GREEN,
        "tests/refunds/test_refunds.py::test_full_refund_emits_event": GREEN,
        "tests/refunds/test_refunds.py::test_partial_refund_emits_event": GREEN,
        "tests/events/test_notifications.py::test_shipped_notification_sent": "PPFPPPFPPF",
        "tests/i18n/test_locale.py::test_default_currency": GREEN,
        "tests/cart/test_cart_cache.py::test_cache_hit": GREEN,
        "tests/cart/test_cart_cache.py::test_cache_miss_loads_db": GREEN,
        "tests/cart/test_cart_cache.py::test_cache_invalidated_on_update": GREEN,
        "tests/sessions/test_sessions.py::test_session_roundtrip": GREEN,
        "tests/sessions/test_sessions.py::test_session_expiry": GREEN,
        "tests/api/test_cart_api.py::test_cart_persists": GREEN,
        "tests/customers/test_signup.py::test_signup_sends_welcome": GREEN,
        "tests/customers/test_signup.py::test_signup_creates_loyalty_account": GREEN,
        "tests/loyalty/test_enroll.py::test_enroll_existing_customer": GREEN,
        "tests/api/test_rate_limit.py::test_burst_window": GREEN,
        "tests/e2e/test_checkout_flow.py::test_guest_checkout": GREEN,
        "tests/e2e/test_checkout_flow.py::test_saved_card_checkout": GREEN,
        "tests/e2e/test_account.py::test_login_page_renders": GREEN,
        "tests/api/test_resilience.py::test_retry_after_connection_refused": GREEN,
    },
    "owners": {
        "src/shop/pricing/": "team-pricing",
        "tests/pricing/": "team-pricing",
        "src/shop/checkout/": "team-checkout",
        "tests/checkout/": "team-checkout",
        "src/shop/refunds/": "team-payments",
        "tests/refunds/": "team-payments",
        "src/shop/events/": "team-platform",
        "tests/events/": "team-platform",
        "src/shop/cart/": "team-cart",
        "tests/cart/": "team-cart",
        "src/shop/api/": "team-api",
        "tests/api/": "team-api",
        "tests/fixtures/": "team-qa",
        "tests/customers/": "team-accounts",
        "tests/loyalty/": "team-loyalty",
        "src/shop/i18n/": "team-web",
        "tests/e2e/": "team-web",
    },
    "logs": {
        "tests/events/test_notifications.py::test_shipped_notification_sent": [
            "notification worker picked up order.shipped after 2.4s (queue depth 31)",
        ],
        "job:integration": [
            "Starting service containers: postgres:16, redis:7",
            "redis:7 failed its health check after 5 retries; continuing without it",
        ],
        "job:e2e": [
            "Run npx playwright install chromium",
            "Skipping browser download: PLAYWRIGHT_SKIP_BROWSER_DOWNLOAD is set",
        ],
    },
}  # fmt: skip

DECISIONS: dict[str, Any] = {
    "D01": "approve",
    "D02": {"decision": "edit", "severity": "high", "note": "refund events feed the ledger"},
    "D04": {
        "decision": "edit",
        "owner": "team-web",
        "note": "locale defaults belong to the web team",
    },
    "D05": "approve",
    "D06": "approve",
    "D07": {"decision": "reject", "note": "stable for weeks; fix the rate-limit window instead"},
    "D08": "approve",
}

# (label, classification, suspect commit or None, tests, why)
EXPECTED: list[tuple[str, str, Any, list[str], str]] = [
    ("Float discount math", "regression", "9f3c2e1", [
        "tests/pricing/test_discounts.py::test_percentage_discount",
        "tests/pricing/test_discounts.py::test_stacked_discounts",
        "tests/checkout/test_totals.py::test_order_total_with_coupon",
        "tests/api/test_cart_api.py::test_cart_summary_discount",
    ], "commit 9f3c2e1 multiplies a Decimal by a float in apply_percentage; four tests in three files fail in that frame"),
    ("Refund event never emitted", "regression", "7d2b5f0", [
        "tests/refunds/test_refunds.py::test_full_refund_emits_event",
        "tests/refunds/test_refunds.py::test_partial_refund_emits_event",
    ], "commit 7d2b5f0 moved the refund event after the commit and edited these tests; they now time out waiting for it"),
    ("Slow notification worker", "flaky", None, [
        "tests/events/test_notifications.py::test_shipped_notification_sent",
    ], "a timing test with an intermittent history (PPFPPPFPPF)"),
    ("Locale default", "unknown", None, [
        "tests/i18n/test_locale.py::test_default_currency",
    ], "newly failing, but no rule and no recent commit explains it; it goes to a person"),
    ("Redis is down", "environment", None, [
        "tests/cart/test_cart_cache.py::test_cache_hit",
        "tests/cart/test_cart_cache.py::test_cache_miss_loads_db",
        "tests/cart/test_cart_cache.py::test_cache_invalidated_on_update",
        "tests/sessions/test_sessions.py::test_session_roundtrip",
        "tests/sessions/test_sessions.py::test_session_expiry",
        "tests/api/test_cart_api.py::test_cart_persists",
    ], "the redis service container is down; six tests in three files get connection refused"),
    ("Shared customer email", "test_data", "5b6d8a3", [
        "tests/customers/test_signup.py::test_signup_sends_welcome",
        "tests/customers/test_signup.py::test_signup_creates_loyalty_account",
        "tests/loyalty/test_enroll.py::test_enroll_existing_customer",
    ], "commit 5b6d8a3 made three tests share one fixture customer, so the second insert hits the unique email constraint"),
    ("Rate-limit window", "flaky", None, [
        "tests/api/test_rate_limit.py::test_burst_window",
    ], "failed once and passed on retry; its history was green, so the quarantine waits for review"),
    ("Chromium not installed", "environment", None, [
        "tests/e2e/test_checkout_flow.py::test_guest_checkout",
        "tests/e2e/test_checkout_flow.py::test_saved_card_checkout",
        "tests/e2e/test_account.py::test_login_page_renders",
    ], "the e2e job skipped the browser download, so Playwright cannot launch Chromium"),
]  # fmt: skip

NOT_BLAMED = ["a41c9e2", "3e8a1c4"]
PASSING_DECOYS = ["tests/api/test_resilience.py::test_retry_after_connection_refused"]
DECOYS = [
    "The refund and shipping-notification timeouts look alike (same exception, same wait_for frame) but stay in separate clusters: one is a regression, the other is flaky.",
    "Commit a41c9e2 (dev-erin) touches only docs, the README and the admin report export, and is never a candidate.",
    "Commit 3e8a1c4 (dev-dana) touches src/shop/pricing/currency.py, next to the discount code, and ranks below the real culprit without being blamed.",
    "test_retry_after_connection_refused passes; the Connection refused line in its captured output is not a failure.",
    "The Redis outage and the missing Chromium build are both environment problems but different outages: two clusters, two infra tickets.",
]  # fmt: skip


def expected_json() -> dict[str, Any]:
    return {
        "clusters": [
            {"label": label, "classification": cls, "suspect": sus, "tests": tests, "why": why}
            for label, cls, sus, tests, why in EXPECTED
        ],
        "not_blamed": NOT_BLAMED,
        "passing_decoys": PASSING_DECOYS,
        "decoys": DECOYS,
    }


def inputs() -> dict[str, Any]:
    return {
        "junit": [{"name": k, "xml": v} for k, v in junit_files().items()],
        "context": json.loads(json.dumps(CONTEXT)),
    }


def sample_files() -> dict[str, str]:
    files = {f"junit/{k}": v for k, v in junit_files().items()}
    files["context.json"] = json.dumps(CONTEXT, indent=2) + "\n"
    files["decisions.json"] = json.dumps({"decisions": DECISIONS}, indent=2) + "\n"
    files["expected.json"] = json.dumps(expected_json(), indent=2) + "\n"
    return files


def write_sample(directory: str | Path) -> list[Path]:
    out = Path(directory)
    written = []
    for name, text in sample_files().items():
        p = out / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")
        written.append(p)
    return written
