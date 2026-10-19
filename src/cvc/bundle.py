"""Seed-context bundles: rank-preserving dedupe, text from source, budgeted packing."""

from __future__ import annotations

import posixpath
from dataclasses import asdict, dataclass, replace
from typing import Callable

ReadLines = Callable[[str], list[str]]
CountTokens = Callable[[str], int]


def norm_path(path: str) -> str:
    """Canonical repo-relative path, so `./a/b.py` and `a/b.py` compare equal."""
    return posixpath.normpath(path)


@dataclass(frozen=True)
class Span:
    """Lines `start_line..end_line` (1-based, inclusive) of `file`."""

    file: str
    start_line: int
    end_line: int
    content: str = ""


@dataclass
class Bundle:
    instance_id: str
    method: str
    spans: list[Span]
    n_tokens: int
    latency_s: float
    gpu_s: float
    offline_cost_ref: str | None = None
    dropped: int = 0  # ranked pieces whose file was missing or whose range was past EOF


def _subtract(lo: int, hi: int, a: int, b: int) -> list[tuple[int, int]]:
    """Pieces of [lo, hi] not covered by [a, b]."""
    if b < lo or a > hi:
        return [(lo, hi)]
    pieces = []
    if lo < a:
        pieces.append((lo, a - 1))
    if b < hi:
        pieces.append((b + 1, hi))
    return pieces


def dedupe_ranked(spans: list[Span]) -> list[Span]:
    """Keep each line once, at its highest rank; uncovered pieces keep their position.

    A piece keeps its slice of `content` when the content has one line per range line.
    """
    covered: dict[str, list[tuple[int, int]]] = {}
    out: list[Span] = []
    for s in spans:
        f = norm_path(s.file)
        pieces = [(s.start_line, s.end_line)]
        for a, b in covered.get(f, []):
            pieces = [p for lo, hi in pieces for p in _subtract(lo, hi, a, b)]
        lines = s.content.split("\n")
        aligned = s.content != "" and len(lines) == s.end_line - s.start_line + 1
        out.extend(
            Span(f, lo, hi, "\n".join(lines[lo - s.start_line : hi - s.start_line + 1]) if aligned else "")
            for lo, hi in pieces
        )
        covered.setdefault(f, []).append((s.start_line, s.end_line))
    return out


def fill_content(spans: list[Span], read_lines: ReadLines) -> list[Span]:
    """Replace span text with the source file's lines.

    Spans on missing files are dropped and ranges past the end of a file are clamped.
    """
    out: list[Span] = []
    for s in spans:
        try:
            lines = read_lines(s.file)
        except OSError:
            continue
        end = min(s.end_line, len(lines))
        if s.start_line > end:
            continue
        text = "\n".join(lines[s.start_line - 1 : end])
        out.append(Span(s.file, s.start_line, end, text))
    return out


def render_span(s: Span) -> str:
    return f"### {s.file}:{s.start_line}-{s.end_line}\n{s.content}\n"


def _render(spans: list[Span]) -> str:
    return "".join(render_span(s) for s in spans)


def render_bundle(b: Bundle) -> str:
    return _render(b.spans)


def pack_bundle(
    instance_id: str,
    method: str,
    ranked: list[Span],
    read_lines: ReadLines,
    count_tokens: CountTokens,
    budget: int = 8192,
    latency_s: float = 0.0,
    gpu_s: float = 0.0,
) -> Bundle:
    """Pack ranked spans into at most `budget` tokens of rendered text.

    Spans go in whole, in rank order. The first one that does not fit is cut to its
    longest line-prefix that fits, and packing stops: the budget is then full.
    """
    pieces = dedupe_ranked(ranked)
    filled = fill_content(pieces, read_lines)
    kept: list[Span] = []
    for s in filled:
        if count_tokens(_render(kept + [s])) <= budget:
            kept.append(s)
            continue
        lines = s.content.split("\n")
        lo, hi = 0, len(lines) - 1
        while lo < hi:
            mid = (lo + hi + 1) // 2
            cut = replace(s, end_line=s.start_line + mid - 1, content="\n".join(lines[:mid]))
            if count_tokens(_render(kept + [cut])) <= budget:
                lo = mid
            else:
                hi = mid - 1
        if lo > 0:
            kept.append(
                replace(s, end_line=s.start_line + lo - 1, content="\n".join(lines[:lo]))
            )
        break
    return Bundle(
        instance_id, method, kept, count_tokens(_render(kept)), latency_s, gpu_s,
        dropped=len(pieces) - len(filled),
    )


def bundle_to_json(b: Bundle) -> dict:
    return asdict(b)


def bundle_from_json(d: dict) -> Bundle:
    return Bundle(**{**d, "spans": [Span(**s) for s in d["spans"]]})
