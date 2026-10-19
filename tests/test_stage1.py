import pytest

from cvc.bundle import Span
from cvc.stage1 import PRF, file_scores, line_scores, useful_per_token


def ws(text):
    return len(text.split())


def test_line_scores_partial():
    assert line_scores([Span("a.py", 1, 10)], [Span("a.py", 6, 15)]) == PRF(0.5, 0.5, 0.5)


def test_file_scores_path_normalized():
    assert file_scores([Span("./a/b.py", 1, 1)], [Span("a/b.py", 1, 1)]).f1 == 1.0


def test_duplicates_not_double_counted():
    gold = [Span("a.py", 1, 1)]
    once = [Span("a.py", 1, 2, "x y\nz")]
    twice = once + once
    assert line_scores(twice, gold) == line_scores(once, gold)
    assert useful_per_token(twice, gold, ws) == useful_per_token(once, gold, ws)


def test_empty_pred_zero():
    gold = [Span("a.py", 1, 3)]
    assert file_scores([], gold) == PRF(0.0, 0.0, 0.0)
    assert line_scores([], gold) == PRF(0.0, 0.0, 0.0)
    assert useful_per_token([], gold, ws) == 0.0


def test_useful_per_token():
    # spec 4.5: gold-overlapping tokens / bundle tokens; "### a.py:1-2" header is 2 tokens
    pred = [Span("a.py", 1, 2, "x y\nz")]
    assert useful_per_token(pred, [Span("a.py", 1, 1)], ws) == pytest.approx(2 / 5)


def test_useful_per_token_counts_headers():
    pred = [Span("a.py", n, n, "x") for n in range(1, 11)]
    gold = [Span("a.py", n, n) for n in range(1, 6)]
    assert useful_per_token(pred, gold, ws) == pytest.approx(5 / 30)
