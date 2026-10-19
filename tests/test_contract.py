import pytest

from cvc.contract import validate_ranked_line


def good():
    return {
        "instance_id": "SWE-Bench-Verified__python__x",
        "spans": [{"file": "a.py", "start_line": 3, "end_line": 9}],
        "latency_s": 0.5,
        "gpu_s": 0.0,
    }


def test_valid_line_without_content_passes():
    validate_ranked_line(good())


def with_span(**span):
    d = good()
    d["spans"] = [{**d["spans"][0], **span}]
    return d


@pytest.mark.parametrize(
    "line, bad_key",
    [
        ({k: v for k, v in good().items() if k != "spans"}, "spans"),
        (with_span(start_line=10, end_line=9), "start_line"),
        (with_span(start_line=0), "start_line"),
        ({**good(), "latency_s": -1.0}, "latency_s"),
        (with_span(file="/abs/wt-ab12/django/x.py"), "file"),
        (with_span(file="../outside.py"), "file"),
    ],
)
def test_bad_lines_raise_naming_the_key(line, bad_key):
    with pytest.raises(ValueError, match=bad_key):
        validate_ranked_line(line)
