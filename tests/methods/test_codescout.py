"""T10 CodeScout. Pending until retrieve() exists. The plan's adapter tests
(function location -> whole body, keep CodeScout's order, unknown symbol skipped) are added once
a real fork output is saved as tests/fixtures/codescout_out.json (after gate G1)."""

import pytest

from cvc.contract import validate_ranked_line
from cvc.methods.codescout import retrieve

pending = pytest.mark.xfail(raises=NotImplementedError, strict=True, reason="T10 pending: once retrieve() works, delete this `pending` marker")


@pending
def test_output_matches_contract(make_issue, tiny_repo, to_line):
    validate_ranked_line(to_line(retrieve(make_issue("parse_frobnicator crashes on lines without '='"), tiny_repo)))
