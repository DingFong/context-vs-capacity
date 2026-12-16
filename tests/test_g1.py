import json

import pytest

from cvc.g1 import docker_llm_config, validate_inference, validate_report


ID = "sympy__sympy-15875"


def save(tmp_path, value, jsonl=False):
    path = tmp_path / "output.json"
    path.write_text(json.dumps(value) + ("\n" if jsonl else ""))
    return path


@pytest.mark.parametrize("url", ["http://localhost:8000/v1", "http://127.0.0.1:8000/v1", "http://[::1]:8000/v1", "http://0.0.0.0:8000/v1"])
def test_docker_config_rejects_container_local_model_endpoint(url):
    with pytest.raises(ValueError, match="host-reachable"):
        docker_llm_config({"model": "openai/qwen", "api_key": "EMPTY"}, url)


def test_docker_config_preserves_original_and_model_settings():
    original = {"model": "openai/qwen", "api_key": "EMPTY", "temperature": 0.2,
                "base_url": "http://localhost:8000/v1"}
    fixed = docker_llm_config(original, "http://172.17.0.1:8000/v1")
    assert fixed == {**original, "base_url": "http://172.17.0.1:8000/v1"}
    assert original["base_url"] == "http://localhost:8000/v1"


def inference(**changes):
    return {"instance_id": ID, "error": None,
            "test_result": {"git_patch": "diff --git a/x b/x\n"},
            "history": [{"kind": "ActionEvent"}], **changes}


def test_inference_rejects_hidden_conversation_error(tmp_path):
    row = inference(history=[{"kind": "ConversationErrorEvent", "detail": "404 Not Found"}])
    with pytest.raises(ValueError, match="404 Not Found"):
        validate_inference(save(tmp_path, row, True), {ID})


@pytest.mark.parametrize("row, message", [
    (inference(error="worker crashed"), "worker crashed"),
    (inference(test_result={"git_patch": ""}), "empty patch"),
    (inference(history=[]), "history"),
])
def test_inference_rejects_incomplete_runs(tmp_path, row, message):
    with pytest.raises(ValueError, match=message):
        validate_inference(save(tmp_path, row, True), {ID})


def test_inference_checks_complete_ids_and_duplicates(tmp_path):
    path = save(tmp_path, inference(), True)
    validate_inference(path, {ID})
    with pytest.raises(ValueError, match="missing"):
        validate_inference(path, {ID, "django__django-11099"})
    path.write_text(path.read_text() * 2)
    with pytest.raises(ValueError, match="duplicate"):
        validate_inference(path, {ID})


def test_empty_patch_report_is_not_g1_pass(tmp_path):
    report = {"resolved_ids": [], "unresolved_ids": [], "empty_patch_ids": [ID]}
    with pytest.raises(ValueError, match="not scored"):
        validate_report(save(tmp_path, report), {ID})


@pytest.mark.parametrize("field", ["resolved_ids", "unresolved_ids"])
def test_official_scored_result_passes(tmp_path, field):
    report = {"resolved_ids": [], "unresolved_ids": [], field: [ID]}
    validate_report(save(tmp_path, report), {ID})
