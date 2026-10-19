import json
from pathlib import Path

import pytest

from cvc.bundle import (
    Span,
    bundle_from_json,
    bundle_to_json,
    dedupe_ranked,
    fill_content,
    pack_bundle,
    render_bundle,
)

TINY = Path(__file__).parent / "fixtures" / "tinyrepo"


def ws(text):
    return len(text.split())


def read_tiny(path):
    return (TINY / path).read_text().splitlines()


def reader(files):
    def read(path):
        if path not in files:
            raise FileNotFoundError(path)
        return files[path]

    return read


def ranges(spans):
    return [(s.file, s.start_line, s.end_line) for s in spans]


def test_dedupe_preserves_rank():
    out = dedupe_ranked([Span("a.py", 5, 10), Span("a.py", 1, 20)])
    assert ranges(out) == [("a.py", 5, 10), ("a.py", 1, 4), ("a.py", 11, 20)]


def test_dedupe_normalizes_paths():
    out = dedupe_ranked([Span("./a.py", 1, 5), Span("a.py", 1, 5)])
    assert ranges(out) == [("a.py", 1, 5)]


def test_duplicate_costs_once():
    read = reader({"a.py": [f"line {i}" for i in range(1, 31)]})
    once = pack_bundle("i", "m", [Span("a.py", 1, 10)], read, ws, budget=1000)
    twice = pack_bundle(
        "i", "m", [Span("a.py", 1, 10), Span("a.py", 1, 10)], read, ws, budget=1000
    )
    assert twice.spans == once.spans
    assert twice.n_tokens == once.n_tokens


def test_content_comes_from_source():
    b = pack_bundle(
        "i", "m", [Span("frob/parser.py", 1, 3, content="WRONG")], read_tiny, ws,
        budget=1000,
    )
    assert b.spans[0].content == "\n".join(read_tiny("frob/parser.py")[0:3])


def test_fill_drops_missing_files_and_clamps_ranges():
    read = reader({"a.py": ["one", "two", "three"]})
    out = fill_content(
        [Span("ghost.py", 1, 2), Span("a.py", 2, 99), Span("a.py", 50, 60)], read
    )
    assert ranges(out) == [("a.py", 2, 3)]
    assert out[0].content == "two\nthree"


@pytest.mark.parametrize("budget", [3, 10, 25, 60, 1000])
def test_pack_respects_budget(budget):
    ranked = [Span("frob/parser.py", 1, 10), Span("frob/utils.py", 1, 9)]
    b = pack_bundle("i", "m", ranked, read_tiny, ws, budget=budget)
    assert ws(render_bundle(b)) <= budget
    assert b.n_tokens == ws(render_bundle(b))


def test_pack_truncates_oversize_span():
    read = reader({"big.py": [f"x{i}" for i in range(1, 1001)], "b.py": ["y"]})
    b = pack_bundle(
        "i", "m", [Span("big.py", 1, 1000), Span("b.py", 1, 1)], read, ws, budget=50
    )
    assert len(b.spans) == 1
    s = b.spans[0]
    assert (s.file, s.start_line) == ("big.py", 1)
    # header "### big.py:1-N" is 2 tokens, each line 1 token: longest fitting prefix is 48
    assert s.end_line == 48
    assert ws(render_bundle(b)) <= 50


def test_pack_keeps_rank_order():
    ranked = [Span("frob/utils.py", 1, 2), Span("frob/parser.py", 1, 2)]
    b = pack_bundle("i", "m", ranked, read_tiny, ws, budget=1000)
    assert [s.file for s in b.spans] == ["frob/utils.py", "frob/parser.py"]


def test_json_roundtrip():
    b = pack_bundle(
        "i", "bm25", [Span("frob/cache.py", 1, 5)], read_tiny, ws, budget=1000,
        latency_s=1.5, gpu_s=0.25,
    )
    assert bundle_from_json(json.loads(json.dumps(bundle_to_json(b)))) == b


def test_pack_reports_dropped_spans():
    read = reader({"a.py": ["one"]})
    b = pack_bundle("i", "m", [Span("ghost.py", 1, 2), Span("a.py", 1, 1)], read, ws)
    assert b.dropped == 1
    assert ranges(b.spans) == [("a.py", 1, 1)]


def test_dedupe_keeps_matching_content():
    out = dedupe_ranked([Span("a.py", 1, 3, "a\nb\nc"), Span("a.py", 2, 4, "b\nc\nd")])
    assert [(s.start_line, s.end_line, s.content) for s in out] == [(1, 3, "a\nb\nc"), (4, 4, "d")]
