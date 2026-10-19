"""T7 semantic retrieval. Pending until retrieve() exists; then delete the `pending` marker.
The paraphrase test loads the embedding model, so it is marked `model` (run with -m "model or not model")."""

import pytest

from cvc.contract import validate_ranked_line
from cvc.methods.semantic import retrieve

pending = pytest.mark.xfail(raises=NotImplementedError, strict=True, reason="T7 pending: once retrieve() works, delete this `pending` marker")


@pending
@pytest.mark.model
def test_paraphrased_issue_hits_top3(make_issue, tiny_repo):
    # describes frob/cache.py's memoize without naming it
    issue = make_issue("Expensive calls are recomputed every time; results for the same arguments should be remembered.")
    result = retrieve(issue, tiny_repo)
    spans = result[0] if isinstance(result, tuple) else result
    assert "frob/cache.py" in [s["file"] for s in spans[:3]]


@pending
def test_output_matches_contract(make_issue, tiny_repo, to_line):
    validate_ranked_line(to_line(retrieve(make_issue("clamp ignores the upper bound"), tiny_repo)))
