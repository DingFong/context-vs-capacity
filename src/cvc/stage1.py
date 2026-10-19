"""Stage 1: how well retrieved spans match the human-annotated gold context."""

from __future__ import annotations

from typing import NamedTuple

from cvc.bundle import CountTokens, Span, dedupe_ranked, norm_path, render_span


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
    """Gold-overlapping tokens divided by bundle tokens (spec 4.5).

    The denominator is the rendered bundle, headers included, so methods that return
    many short spans pay for their headers. Duplicate lines count once.
    """
    spans = dedupe_ranked(pred)
    total = count_tokens("".join(render_span(s) for s in spans))
    gold_lines = _lines(gold)
    useful = sum(
        count_tokens(line)
        for s in spans
        for n, line in zip(range(s.start_line, s.end_line + 1), s.content.split("\n"))
        if (s.file, n) in gold_lines
    )
    return useful / total if total else 0.0
