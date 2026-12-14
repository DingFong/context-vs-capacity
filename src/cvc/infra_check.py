"""W4: detect infrastructure failures (tunnel drop, VM crash, vLLM restart) for reruns."""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Any, Mapping, Sequence

from cvc.cost import VllmMetricsSnapshot, vllm_metrics_delta

# Patterns indicating tunnel, network, vLLM, or Docker infrastructure failures (not agent bugs).
_INFRA_ERROR_RE = re.compile(
    r"(?i)("
    r"APIConnectionError|ConnectionRefusedError|ConnectionResetError|BrokenPipeError|"
    r"RemoteProtocolError|ConnectError|ReadTimeout|ConnectTimeout|ServiceUnavailableError|"
    # Solver request timed out or the connection was cut (SDK code and litellm wording).
    r"LLMTimeoutError|APITimeoutError|OpenAIException - Connection error|"
    r"Server disconnected without sending a response|"
    r"Connection refused|Connection reset by peer|Cannot connect to host|"
    r"502 Bad Gateway|503 Service Unavailable|504 Gateway Timeout|"
    r"ssh tunnel|tunnel closed|docker\.errors|Cannot connect to the Docker daemon|"
    r"container.*exited unexpectedly"
    r")"
)


def iter_error_texts(row: Mapping[str, Any]) -> list[str]:
    texts: list[str] = []
    err = row.get("error")
    if isinstance(err, str) and err.strip():
        texts.append(err)
    for ev in row.get("history") or []:
        if not isinstance(ev, Mapping):
            continue
        if ev.get("kind") == "ConversationErrorEvent":
            code = ev.get("code")
            if code in ("LLM_SERVICE_UNAVAILABLE", "LLMServiceUnavailableError"):
                texts.append("ServiceUnavailableError")
            elif isinstance(code, str) and code.strip():
                texts.append(code)
            detail = ev.get("detail")
            if isinstance(detail, str) and detail.strip():
                texts.append(detail)
        if ev.get("observation") == "error" or ev.get("source") == "environment":
            for key in ("content", "message", "error"):
                val = ev.get(key)
                if isinstance(val, str) and val.strip():
                    texts.append(val)
    return texts


_iter_error_texts = iter_error_texts


def classify_infra_failure(
    row: Mapping[str, Any],
    metrics_before: VllmMetricsSnapshot | None = None,
    metrics_after: VllmMetricsSnapshot | None = None,
) -> str | None:
    """Return an infra-failure reason string if the run must be rerun, else `None`.

    Normal agent outcomes (empty patch after exploration, max_iterations / step limit) return
    `None` so they remain scored as unresolved.
    """
    if metrics_before is not None and metrics_after is not None:
        try:
            delta = vllm_metrics_delta(metrics_before, metrics_after)
        except ValueError:
            return "vllm_counter_reset"
        if delta["requests"] == 0:
            return "zero_vllm_requests"

    for text in iter_error_texts(row):
        m = _INFRA_ERROR_RE.search(text)
        if m:
            return f"infra_error:{m.group(1)}"

    history = row.get("history") or []
    result = row.get("test_result") if isinstance(row.get("test_result"), Mapping) else {}
    git_patch = result.get("git_patch") if isinstance(result, Mapping) else None
    if not history and not (isinstance(git_patch, str) and git_patch.strip()):
        return "empty_trajectory"

    return None


def partition_output_file(
    path: Path,
    expected_ids: set[str] | None = None,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[str]]:
    """Split an OpenHands `output.jsonl` into `(valid_rows, rejected_rows, missing_ids)`."""
    valid: list[dict[str, Any]] = []
    rejected: list[dict[str, Any]] = []
    seen: set[str] = set()

    with Path(path).open() as f:
        for line_no, raw in enumerate(f, 1):
            if not raw.strip():
                continue
            try:
                row = json.loads(raw)
            except json.JSONDecodeError as exc:
                rejected.append({"instance_id": f"<line:{line_no}>", "infra_reason": f"corrupt_json:{exc.msg}"})
                continue
            inst_id = row.get("instance_id")
            if isinstance(inst_id, str):
                seen.add(inst_id)
            reason = classify_infra_failure(row)
            if reason is not None:
                rejected.append({**row, "infra_reason": reason})
            else:
                valid.append(row)

    missing = sorted(expected_ids - seen) if expected_ids is not None else []
    return valid, rejected, missing


def _load_expected_ids(path: Path) -> set[str]:
    return {line.strip() for line in path.read_text().splitlines() if line.strip()}


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Check OpenHands output.jsonl for infrastructure failures (W4 / H6).")
    parser.add_argument("output_jsonl", type=Path, help="Path to OpenHands inference output.jsonl")
    parser.add_argument("--instances", type=Path, default=None, help="Optional newline-separated expected SWE-bench IDs")
    args = parser.parse_args(argv)

    expected = _load_expected_ids(args.instances) if args.instances else None
    valid, rejected, missing = partition_output_file(args.output_jsonl, expected_ids=expected)

    print(f"valid={len(valid)} rejected={len(rejected)} missing={len(missing)}")
    for r in rejected:
        print(f"  RERUN {r.get('instance_id')}: {r['infra_reason']}")
    for m in missing:
        print(f"  MISSING {m}")
    return 0 if (not rejected and not missing) else 1


if __name__ == "__main__":
    raise SystemExit(main())
