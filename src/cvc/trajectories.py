"""Observed code lines from native OpenHands EvalOutput history (T12).

Only paired, successful observations count, in observation order. File-editor
views use displayed line numbers; terminal reads support a single cat, sed -n,
head, or rg -n, optionally preceded by cd DIR &&. Shell commands are parsed,
never executed. Pipelines, redirection, compound commands and unsupported flags
are skipped rather than guessed. Search results count matching lines, not whole
files. Edits and text quoted in model messages do not count as read actions.

Absolute /testbed/ and /workspace/<repo>/ paths become repo-relative. Relative
paths use the observation's working_dir when it identifies the repo; otherwise
repo root is assumed. Outside paths and parent traversal are ignored. Numbered
views count only visible lines, so clipped gaps are never filled. Plain command
output has no reliable clipping offsets: clipped outputs are ignored. Duplicates
are removed without a token budget. Scoring re-reads content at base_commit.
"""

from __future__ import annotations

import json
import posixpath
import re
import shlex
from pathlib import Path

from cvc.bundle import Span, dedupe_ranked


def _relative(path: str, cwd: str = '') -> str | None:
    if not path.startswith('/') and cwd:
        path = posixpath.join(cwd, path)
    path = posixpath.normpath(path)
    if path.startswith('/testbed/'):
        path = path[len('/testbed/'):]
    elif path.startswith('/workspace/'):
        parts = path.split('/', 3)
        if len(parts) != 4:
            return None
        path = parts[3]
    elif path.startswith('/'):
        return None
    if path in {'', '.', '..'} or path.startswith('../'):
        return None
    return path


def _text(observation: dict) -> str:
    return '\n'.join(c.get('text', '') for c in observation.get('content', [])
                     if isinstance(c, dict) and c.get('type') == 'text')


def _ranges(path: str | None, numbers: list[int]) -> list[Span]:
    if path is None:
        return []
    out = []
    for n in numbers:
        if n < 1:
            continue
        if out and out[-1].end_line + 1 == n:
            out[-1] = Span(path, out[-1].start_line, n)
        else:
            out.append(Span(path, n, n))
    return out


def _numbered(text: str) -> list[int]:
    return [int(m.group(1)) for line in text.splitlines()
            if (m := re.match(r'^\s*(\d+)\t', line))]


def _terminal(action: dict, observation: dict) -> list[Span]:
    try:
        args = shlex.split(action.get('command', ''))
    except ValueError:
        return []
    cwd = observation.get('metadata', {}).get('working_dir', '')
    if len(args) >= 4 and args[0] == 'cd' and args[2] == '&&':
        cwd = posixpath.normpath(posixpath.join(cwd, args[1]))
        args = args[3:]
    # Resolve cd against the server directory before applying the repo-root fallback.
    if cwd == '/workspace':
        cwd = ''
    if not args or any(re.search(r'[|;&<>`\n]|\$\(', arg) for arg in args):
        return []
    text = _text(observation)
    if any(marker in text.lower() for marker in ('[output clipped', '[output truncated', '<response clipped')):
        return []
    lines = text.splitlines()
    name, rest = args[0], args[1:]
    if name == 'rg' and rest and rest[0] == '-n':
        if len(rest) not in {2, 3} or any(a.startswith('-') for a in rest[1:]):
            return []
        spans = []
        for line in lines:
            if len(rest) == 3 and (match := re.match(r'^(\d+):(.*)$', line)):
                spans.extend(_ranges(_relative(rest[2], cwd), [int(match[1])]))
            elif (match := re.match(r'^(.+?):(\d+):(.*)$', line)):
                spans.extend(_ranges(_relative(match[1], cwd), [int(match[2])]))
        # Merge neighboring hits while retaining gaps and file ordering.
        merged = []
        for s in spans:
            if merged and merged[-1].file == s.file and merged[-1].end_line + 1 == s.start_line:
                merged[-1] = Span(s.file, merged[-1].start_line, s.end_line)
            else:
                merged.append(s)
        return merged
    start, limit = 1, len(lines)
    if name == 'cat':
        if len(rest) == 2 and rest[0] == '-n':
            return _ranges(_relative(rest[1], cwd), _numbered(text))
        if len(rest) != 1 or rest[0].startswith('-'):
            return []
    elif name == 'sed':
        if len(rest) != 3 or rest[0] != '-n':
            return []
        match = re.fullmatch(r'(\d+)(?:,(\d+|\$))?p', rest[1])
        if not match:
            return []
        start = int(match[1])
        end = match[2]
        limit = len(lines) if end == '$' else int(end or start) - start + 1
    elif name == 'head':
        limit = 10
        if len(rest) == 3 and rest[0] == '-n' and rest[1].isdigit():
            limit = int(rest[1])
        elif len(rest) == 2 and re.fullmatch(r'-\d+', rest[0]):
            limit = int(rest[0][1:])
        elif len(rest) != 1 or rest[0].startswith('-'):
            return []
    else:
        return []
    count = min(len(lines), max(0, limit))
    return _ranges(_relative(rest[-1], cwd), list(range(start, start + count)))


def viewed_spans(traj_path: Path) -> list[Span]:
    """Return repo-relative ranges actually displayed, deduplicated, unbudgeted.

    Accept a native history list or a JSON object with a `history` list, including
    the T6 fixture. Invalid top-level schemas raise ValueError. Unknown events
    and observations without a matching action are ignored.
    """
    document = json.loads(Path(traj_path).read_text())
    history = document.get('history') if isinstance(document, dict) else document
    if not isinstance(history, list):
        raise ValueError('trajectory must contain a history list')
    actions = {}
    spans = []
    for event in history:
        if not isinstance(event, dict):
            continue
        if event.get('kind') == 'ActionEvent':
            actions[event.get('id')] = event.get('action') or {}
        elif event.get('kind') == 'ObservationEvent':
            action = actions.get(event.get('action_id'), {})
            observation = event.get('observation') or {}
            exit_code = observation.get('exit_code', observation.get('metadata', {}).get('exit_code', 0))
            if observation.get('is_error') or exit_code not in (0, None) or observation.get('timeout'):
                continue
            if action.get('kind') == 'FileEditorAction' and action.get('command') == 'view':
                spans.extend(_ranges(_relative(action.get('path', '')), _numbered(_text(observation))))
            elif action.get('kind') == 'TerminalAction':
                spans.extend(_terminal(action, observation))
    return dedupe_ranked(spans)
