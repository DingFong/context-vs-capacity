"""G1 preparation and evidence checks; never starts inference or evaluation.

The model client runs inside the OpenHands container. Its localhost:8000 is
the agent server, not host vLLM. Use a reachable host address instead.
"""

from __future__ import annotations

import argparse
import ipaddress
import json
from pathlib import Path
from urllib.parse import urlsplit


def docker_llm_config(original: dict, base_url: str) -> dict:
    """Copy a model config with an explicit container-to-host endpoint.

    Address validation is not a connectivity check. The caller must verify
    /v1/models from the container network before attempting inference.
    """
    url = urlsplit(base_url)
    host = url.hostname or ""
    local = host.lower().rstrip(".") in {"localhost", "localhost.localdomain"}
    try:
        address = ipaddress.ip_address(host)
        local = local or address.is_loopback or address.is_unspecified
    except ValueError:
        pass
    if (url.scheme not in {"http", "https"} or not host or local
            or url.path.rstrip("/") != "/v1" or url.query or url.fragment):
        raise ValueError("base_url must be a host-reachable HTTP(S) /v1 endpoint, not container localhost")
    return {**original, "base_url": base_url.rstrip("/")}


def validate_inference(path: Path, expected_ids: set[str]) -> None:
    """Reject failed OpenHands runs, including errors hidden by error=None.

    G1 needs an actual patch for the official harness to execute tests. Empty
    patches remain valid predictions for general experiment bookkeeping.
    """
    seen: set[str] = set()
    for n, raw in enumerate(Path(path).read_text().splitlines(), 1):
        if not raw.strip():
            continue
        row = json.loads(raw)
        if not isinstance(row, dict):
            raise ValueError(f"line {n}: inference must be an object")
        instance_id = row.get("instance_id")
        if not isinstance(instance_id, str) or instance_id not in expected_ids:
            raise ValueError(f"line {n}: unexpected instance_id {instance_id!r}")
        if instance_id in seen:
            raise ValueError(f"duplicate instance_id {instance_id}")
        seen.add(instance_id)
        if row.get("error"):
            raise ValueError(f"{instance_id}: {row['error']}")
        history = row.get("history")
        if not isinstance(history, list) or not history:
            raise ValueError(f"{instance_id}: missing conversation history")
        for event in history:
            if not isinstance(event, dict):
                raise ValueError(f"{instance_id}: invalid history event")
            if event.get("kind") == "ConversationErrorEvent":
                raise ValueError(f"{instance_id}: conversation error: {event.get('detail', event.get('code'))}")
        result = row.get("test_result")
        patch = result.get("git_patch") if isinstance(result, dict) else None
        if not isinstance(patch, str) or not patch.strip():
            raise ValueError(f"{instance_id}: empty patch; official harness may skip it")
    if not seen or seen != expected_ids:
        raise ValueError(f"missing inference outputs: {sorted(expected_ids - seen)}")


def validate_report(path: Path, expected_ids: set[str]) -> None:
    """Require an official resolved/unresolved classification for every task."""
    report = json.loads(Path(path).read_text())
    if not isinstance(report, dict):
        raise ValueError("official report must be an object")
    groups = []
    for field in ("resolved_ids", "unresolved_ids"):
        ids = report.get(field)
        if not isinstance(ids, list) or any(not isinstance(i, str) for i in ids):
            raise ValueError(f"official report requires {field} as a list of IDs")
        groups.append(set(ids))
    if groups[0] & groups[1]:
        raise ValueError("official report has conflicting resolved/unresolved IDs")
    missing = expected_ids - set.union(*groups)
    if not expected_ids or missing:
        raise ValueError(f"G1 not scored as resolved or unresolved: {sorted(missing)}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    config = commands.add_parser("config", help="write a NEW Docker-safe model config")
    config.add_argument("source", type=Path)
    config.add_argument("output", type=Path)
    config.add_argument("--base-url", required=True)
    for name in ("inference", "report", "predictions"):
        check = commands.add_parser(name)
        check.add_argument("path", type=Path)
        check.add_argument("--instances", type=Path, required=True)
    args = parser.parse_args()
    try:
        if args.command == "config":
            original = json.loads(args.source.read_text())
            fixed = docker_llm_config(original, args.base_url)
            # Exclusive creation preserves experimental configurations.
            with args.output.open("x") as stream:
                stream.write(json.dumps(fixed, indent=2) + "\n")
        else:
            ids = set(args.instances.read_text().split())
            if not ids:
                raise ValueError("instances file is empty")
            if args.command == "predictions":
                from cvc.predictions import validate_predictions

                validate_predictions(args.path, ids, require_all=True)
            else:
                {"inference": validate_inference, "report": validate_report}[args.command](args.path, ids)
    except (ValueError, OSError) as exc:
        parser.exit(1, f"{exc}\n")
    print(f"{args.command}: OK")


if __name__ == "__main__":
    main()
