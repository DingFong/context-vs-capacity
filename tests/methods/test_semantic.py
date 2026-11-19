"""T8 semantic retrieval. Pending until retrieve() exists; then delete the `pending` marker.
The paraphrase test loads the embedding model, so it is marked `model` (run with -m "model or not model")."""

import pytest

from cvc.contract import validate_ranked_line
from cvc.methods.semantic import retrieve

pending = pytest.mark.xfail(raises=NotImplementedError, strict=True, reason="T8 pending: once retrieve() works, delete this `pending` marker")


@pytest.mark.model
def test_paraphrased_issue_hits_top3(make_issue, tiny_repo):
    # describes frob/cache.py's memoize without naming it
    issue = make_issue("Expensive calls are recomputed every time; results for the same arguments should be remembered.")
    result = retrieve(issue, tiny_repo)
    spans = result[0] if isinstance(result, tuple) else result
    assert "frob/cache.py" in [s["file"] for s in spans[:3]]


def test_output_matches_contract(make_issue, tiny_repo, to_line):
    validate_ranked_line(to_line(retrieve(make_issue("clamp ignores the upper bound"), tiny_repo)))


class _FakeModel:
    """Stands in for SentenceTransformer: one fixed vector per text, no download."""

    def __init__(self, device):
        self.device = device

    def encode(self, texts, normalize_embeddings=True):
        import numpy as np
        return np.ones((len(texts), 4)) / 2


@pytest.mark.parametrize("device,on_gpu", [("cuda:0", True), ("cpu", False), ("mps", False)])
def test_reports_gpu_seconds_only_on_cuda(monkeypatch, make_issue, tiny_repo, device, on_gpu):
    import cvc.methods.semantic as semantic
    monkeypatch.setattr(semantic, "_get_model", lambda: _FakeModel(device))
    monkeypatch.setattr(semantic, "_index_cache", {})
    result = retrieve(make_issue("clamp ignores the upper bound"), tiny_repo)
    assert isinstance(result, tuple) == on_gpu
    if on_gpu:
        spans, gpu_s = result
        assert spans and gpu_s > 0
