import json

import pytest

from cvc.predictions import validate_predictions

EXPECTED = {"astropy__astropy-12907", "django__django-11099"}


def write(tmp_path, *lines):
    path = tmp_path / "preds.jsonl"
    path.write_text("".join(json.dumps(line) + "\n" for line in lines))
    return path


def pred(instance_id="astropy__astropy-12907", **overrides):
    return {
        "instance_id": instance_id,
        "model_name_or_path": "qwen3-4b",
        "model_patch": "diff --git a/x.py b/x.py\n",
        **overrides,
    }


def test_valid_line_passes(tmp_path):
    validate_predictions(
        write(tmp_path, pred(), pred("django__django-11099", model_patch="")), EXPECTED
    )


def test_missing_model_patch_raises(tmp_path):
    line = {k: v for k, v in pred().items() if k != "model_patch"}
    with pytest.raises(ValueError, match="model_patch"):
        validate_predictions(write(tmp_path, line), EXPECTED)


def test_contextbench_id_rejected(tmp_path):
    line = pred("SWE-Bench-Verified__python__maintenance__bugfix__8adb3e00")
    with pytest.raises(ValueError, match="instance_id"):
        validate_predictions(write(tmp_path, line), EXPECTED)


def test_empty_file_raises(tmp_path):
    with pytest.raises(ValueError, match="no predictions"):
        validate_predictions(write(tmp_path), EXPECTED)


def test_duplicate_ids_raise(tmp_path):
    with pytest.raises(ValueError, match="duplicate"):
        validate_predictions(write(tmp_path, pred(), pred()), EXPECTED)


def test_require_all_flags_missing_ids(tmp_path):
    path = write(tmp_path, pred())
    validate_predictions(path, EXPECTED)
    with pytest.raises(ValueError, match="django__django-11099"):
        validate_predictions(path, EXPECTED, require_all=True)
