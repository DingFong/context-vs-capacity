"""W3 (T16): build `oracle-loc` prompts from gold file, class, and function names."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Mapping, Sequence

from cvc.bundle import norm_path
from cvc.tasks import IssueInput

# Fixed wrapper template so `oracle-loc` differs from `tool` only in this location block.
ORACLE_LOC_HEADER = (
    "<oracle_locations>\n"
    "The following repository files and symbols are the relevant locations for this issue:\n"
)
ORACLE_LOC_FOOTER = "</oracle_locations>\n\n"


def _normalize_location(loc: Mapping[str, Any]) -> dict[str, str]:
    file = norm_path(str(loc.get("file") or ""))
    class_name = str(loc.get("class_name") or "").strip()
    function_name = str(loc.get("function_name") or "").strip()
    return {"file": file, "class_name": class_name, "function_name": function_name}


def _parse_symbol_entry(entry: str, fallback_file: str = "") -> dict[str, str] | None:
    """Parse `'path/to/file.py:Class.method'` or `'path/to/file.py:func'` into a location dict."""
    if ":" in entry:
        file_part, sym = entry.split(":", 1)
        file_norm = norm_path(file_part.strip())
    elif fallback_file:
        file_norm, sym = norm_path(fallback_file.strip()), entry
    else:
        return None
    if not file_norm or file_norm == ".":
        return None
    sym = sym.strip()
    if "." in sym:
        cls, fn = sym.rsplit(".", 1)
    else:
        cls, fn = "", sym
    return {"file": file_norm, "class_name": cls, "function_name": fn}


def _parse_locagent_row(row: Mapping[str, Any]) -> list[dict[str, str]]:
    """Normalize CodeScout `locations` or `SWE-bench_Verified-locagent` (`file_changes` / legacy) rows."""
    if isinstance(row.get("locations"), list):
        return [_normalize_location(item) for item in row["locations"] if item.get("file")]

    out: list[dict[str, str]] = []
    seen: set[tuple[str, str, str]] = set()

    def _add(loc: dict[str, str]) -> None:
        key = (loc["file"], loc["class_name"], loc["function_name"])
        if key not in seen and loc["file"] and loc["file"] != ".":
            seen.add(key)
            out.append(loc)

    # Real Hugging Face `OpenHands/SWE-bench_Verified-locagent` schema: `file_changes`.
    if isinstance(row.get("file_changes"), list):
        for fc in row["file_changes"]:
            if not isinstance(fc, Mapping):
                continue
            file_norm = norm_path(str(fc.get("file") or "").strip())
            if not file_norm or file_norm == ".":
                continue
            changes = fc.get("changes") if isinstance(fc.get("changes"), Mapping) else {}
            added_for_file = 0
            for key in ("edited_entities", "added_entities"):
                for entry in changes.get(key) or []:
                    if isinstance(entry, str):
                        parsed = _parse_symbol_entry(entry, fallback_file=file_norm)
                        if parsed is not None:
                            _add(parsed)
                            added_for_file += 1
            if added_for_file == 0:
                for key in ("edited_modules", "added_modules"):
                    for entry in changes.get(key) or []:
                        if isinstance(entry, str):
                            parsed = _parse_symbol_entry(entry, fallback_file=file_norm)
                            if parsed is not None:
                                _add(parsed)
                                added_for_file += 1
            if added_for_file == 0:
                _add({"file": file_norm, "class_name": "", "function_name": ""})
        return out

    seen_files: set[str] = set()
    for entry in row.get("edited_functions") or []:
        if not isinstance(entry, str) or ":" not in entry:
            continue
        parsed = _parse_symbol_entry(entry)
        if parsed is not None:
            seen_files.add(parsed["file"])
            _add(parsed)

    for file_entry in row.get("edited_files") or []:
        file_norm = norm_path(str(file_entry).strip())
        if file_norm and file_norm not in seen_files:
            seen_files.add(file_norm)
            _add({"file": file_norm, "class_name": "", "function_name": ""})
    return out


def format_oracle_loc_block(locations: Sequence[Mapping[str, Any]]) -> str:
    """Format gold locations into the fixed CodeScout-style location block."""
    if not locations:
        return ""
    lines: list[str] = []
    for raw in locations:
        loc = _normalize_location(raw)
        if not loc["file"] or loc["file"] == ".":
            continue
        symbol = ".".join(p for p in (loc["class_name"], loc["function_name"]) if p)
        if symbol:
            lines.append(f"- {loc['file']}: {symbol}")
        else:
            lines.append(f"- {loc['file']}")
    if not lines:
        return ""
    return f"{ORACLE_LOC_HEADER}" + "\n".join(lines) + f"\n{ORACLE_LOC_FOOTER}"


def format_oracle_loc_prompt(problem_statement: str, locations: Sequence[Mapping[str, Any]]) -> str:
    """Prepend gold locations before `problem_statement`, leaving the issue text unchanged."""
    block = format_oracle_loc_block(locations)
    return f"{block}{problem_statement}" if block else problem_statement


def strip_oracle_loc_block(prompt: str) -> str:
    """Remove the leading `<oracle_locations>` block if present, returning the raw issue text."""
    if not prompt.startswith(ORACLE_LOC_HEADER):
        return prompt
    end = prompt.find(ORACLE_LOC_FOOTER, len(ORACLE_LOC_HEADER))
    if end == -1:
        return prompt
    return prompt[end + len(ORACLE_LOC_FOOTER) :]


def load_gold_locations(path: Path) -> dict[str, list[dict[str, str]]]:
    """Load gold locations JSONL keyed by SWE-bench `instance_id`, rejecting duplicates."""
    out: dict[str, list[dict[str, str]]] = {}
    with Path(path).open() as f:
        for raw in f:
            if not raw.strip():
                continue
            row = json.loads(raw)
            inst_id = row["instance_id"]
            if inst_id in out:
                raise ValueError(f"duplicate instance_id {inst_id!r} in {path}")
            out[inst_id] = _parse_locagent_row(row)
    return out


def build_oracle_loc_rows(
    issues: Sequence[IssueInput],
    locations_by_id: Mapping[str, Sequence[Mapping[str, Any]]],
) -> list[dict[str, object]]:
    """Build OpenHands/SWE-bench JSONL rows for the `oracle-loc` E1 condition."""
    missing = [
        i.original_inst_id
        for i in issues
        if i.original_inst_id not in locations_by_id and i.instance_id not in locations_by_id
    ]
    if missing:
        raise ValueError(f"missing gold locations for {len(missing)} tasks: {missing[:5]}")

    rows: list[dict[str, object]] = []
    for issue in issues:
        locs = locations_by_id.get(issue.original_inst_id, locations_by_id.get(issue.instance_id, ()))
        block = format_oracle_loc_block(locs)
        if not block:
            raise ValueError(f"{issue.original_inst_id}: oracle-loc requires at least one gold location")
        rows.append(
            {
                "instance_id": issue.original_inst_id,
                "contextbench_id": issue.instance_id,
                "repo": issue.repo,
                "base_commit": issue.base_commit,
                "condition": "oracle-loc",
                "n_locations": len(locs),
                "problem_statement": f"{block}{issue.problem_statement}",
            }
        )
    return rows


def write_oracle_loc_dataset(
    issues: Sequence[IssueInput],
    locations_by_id: Mapping[str, Sequence[Mapping[str, Any]]],
    out_path: Path,
) -> int:
    """Write `oracle-loc` prompt rows to `out_path` as JSONL and return the row count."""
    rows = build_oracle_loc_rows(issues, locations_by_id)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("w") as f:
        for row in rows:
            f.write(json.dumps(row) + "\n")
    return len(rows)
