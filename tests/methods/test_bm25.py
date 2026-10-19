"""T7 BM25. Pending until retrieve() exists; then delete the `pending` marker."""

import pytest

from cvc.contract import validate_ranked_line
from cvc.methods.bm25 import retrieve

pending = pytest.mark.xfail(raises=NotImplementedError, strict=True, reason="T7 pending: once retrieve() works, delete this `pending` marker")


@pending
def test_distinctive_identifier_ranks_first(make_issue, tiny_repo):
    spans = retrieve(make_issue("parse_frobnicator crashes on lines without '='"), tiny_repo)
    top = spans[0]
    assert top["file"] == "frob/parser.py"
    assert top["start_line"] <= 4 <= top["end_line"]  # def parse_frobnicator


@pending
def test_output_matches_contract(make_issue, tiny_repo, to_line):
    validate_ranked_line(to_line(retrieve(make_issue("normalize_name keeps trailing spaces"), tiny_repo)))
