"""Shared helpers for method tests: the tiny fixture repo and fake issues (no git, no network)."""

from pathlib import Path

import pytest

from cvc.tasks import IssueInput

TINY = Path(__file__).parent.parent / "fixtures" / "tinyrepo"


@pytest.fixture
def tiny_repo() -> Path:
    """frob/parser.py (parse_frobnicator at line 4), frob/utils.py (normalize_name at 8), frob/cache.py (memoize at 6)."""
    return TINY


@pytest.fixture
def make_issue():
    def make(text: str) -> IssueInput:
        return IssueInput("cb-test", "org__tiny-1", "org/tiny", "unused", "0" * 40, text)

    return make


@pytest.fixture
def to_line():
    """Wrap retrieve() output the way the shared CLI does, so tests can call validate_ranked_line."""
    def wrap(result) -> dict:
        spans, gpu_s, earlier_s = (*result, 0.0)[:3] if isinstance(result, tuple) else (result, 0.0, 0.0)
        return {"instance_id": "cb-test", "spans": spans, "latency_s": earlier_s, "gpu_s": gpu_s}

    return wrap
