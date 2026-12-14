"""The bundled sample: every planted problem is found and no decoy is taken for one."""

from __future__ import annotations

import json

from failsleuth import investigate
from failsleuth.sample import (
    DECISIONS,
    EXPECTED,
    NOT_BLAMED,
    PASSING_DECOYS,
    expected_json,
    sample_files,
)


def test_expected_json_matches_the_engine(sample):
    report = investigate(sample["junit"], sample["context"], decisions=DECISIONS)
    exp = json.loads(sample_files()["expected.json"])
    assert exp == expected_json()
    got = [
        {"classification": c["classification"], "suspect": c["suspect"]["sha"] if c["suspect"] else None,
         "tests": c["tests"]}
        for c in report["clusters"]
    ]  # fmt: skip
    want = [{k: e[k] for k in ("classification", "suspect", "tests")} for e in exp["clusters"]]
    assert got == want
    assert len(EXPECTED) == 8
    for c in report["clusters"]:
        assert not any(x["sha"] == NOT_BLAMED[0] for x in c["candidates"])
        if c["suspect"]:
            assert c["suspect"]["sha"] not in NOT_BLAMED
    failing = {t["id"] for t in report["failures"]}
    assert not failing & set(PASSING_DECOYS)
    assert len(failing) == 21 and report["summary"]["failing"] == 20


def test_lookalike_timeouts_stay_apart(sample):
    report = investigate(sample["junit"], sample["context"])
    c2, c3 = report["clusters"][1], report["clusters"][2]
    assert c2["where"] == c3["where"] == "src/shop/events/bus.py:wait_for"
    assert c2["type"] == c3["type"] == "TimeoutError"
    assert (c2["classification"], c3["classification"]) == ("regression", "flaky")


def test_near_miss_commit_ranks_below_the_culprit(sample):
    report = investigate(sample["junit"], sample["context"])
    c1 = report["clusters"][0]
    assert [(x["sha"], x["score"]) for x in c1["candidates"]] == [("9f3c2e1", 4), ("3e8a1c4", 2)]


def test_sample_data_is_synthetic():
    text = "\n".join(sample_files().values())
    assert "example.com" in text and "@" in text
    for domain in ("gmail", "yahoo", "outlook"):
        assert domain not in text
