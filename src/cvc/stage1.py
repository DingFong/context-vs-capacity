"""Stage 1: how well retrieved spans match the human-annotated gold context."""

from __future__ import annotations

from typing import NamedTuple

from cvc.bundle import CountTokens, Span, norm_path


class PRF(NamedTuple):
    precision: float
    recall: float
    f1: float


def _prf(pred: set, gold: set) -> PRF:
    hit = len(pred & gold)
    p = hit / len(pred) if pred else 0.0
    r = hit / len(gold) if gold else 0.0
    f = 2 * p * r / (p + r) if p + r else 0.0
    return PRF(p, r, f)


def _lines(spans: list[Span]) -> set[tuple[str, int]]:
    return {
        (norm_path(s.file), n) for s in spans for n in range(s.start_line, s.end_line + 1)
    }


def file_scores(pred: list[Span], gold: list[Span]) -> PRF:
    return _prf({norm_path(s.file) for s in pred}, {norm_path(s.file) for s in gold})


def line_scores(pred: list[Span], gold: list[Span]) -> PRF:
    return _prf(_lines(pred), _lines(gold))


def useful_per_token(pred: list[Span], gold: list[Span], count_tokens: CountTokens) -> float:
    """Tokens on predicted lines that are gold, divided by all predicted tokens."""
    text: dict[tuple[str, int], str] = {}
    for s in pred:
        for n, line in zip(range(s.start_line, s.end_line + 1), s.content.split("\n")):
            text.setdefault((norm_path(s.file), n), line)
    gold_lines = _lines(gold)
    total = sum(count_tokens(t) for t in text.values())
    useful = sum(count_tokens(t) for key, t in text.items() if key in gold_lines)
    return useful / total if total else 0.0
