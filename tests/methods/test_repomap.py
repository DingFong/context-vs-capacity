"""T9 RepoMap. Pending until retrieve() exists; then delete the `pending` marker."""

import pytest

from cvc.contract import validate_ranked_line
from cvc.methods.repomap import retrieve

pending = pytest.mark.xfail(raises=NotImplementedError, strict=True, reason="T9 pending: once retrieve() works, delete this `pending` marker")


@pending
def test_mentioned_file_in_map(make_issue, tiny_repo):
    spans = retrieve(make_issue("normalize_name in frob/utils.py should also strip underscores"), tiny_repo)
    assert "frob/utils.py" in {s["file"] for s in spans}


@pending
def test_ranges_valid(make_issue, tiny_repo):
    for s in retrieve(make_issue("FrobParser.parse fails on empty input"), tiny_repo):
        n_lines = len((tiny_repo / s["file"]).read_text().splitlines())
        assert 1 <= s["start_line"] <= s["end_line"] <= n_lines


@pending
def test_output_matches_contract(make_issue, tiny_repo, to_line):
    validate_ranked_line(to_line(retrieve(make_issue("memoize grows without bound"), tiny_repo)))
