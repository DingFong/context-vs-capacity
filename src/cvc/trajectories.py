"""Observed code lines from native OpenHands EvalOutput history (T12, decision 0007).

Only paired, successful observations count, in observation order. File-editor
views use their line numbers; terminal reads support a single cat, sed -n or
head, optionally preceded by cd DIR &&. Search output (grep, rg) is metadata,
not a read, as in ContextBench, so it never counts. Shell commands are parsed,
never executed. Pipelines, redirection, compound commands and unsupported flags
are skipped rather than guessed. Edits and text quoted in model messages do not
count as read actions.

Absolute /testbed/ and /workspace/<repo>/ paths become repo-relative. Relative
paths use the observation's working_dir, which the SDK records after the command
ran, so it already includes any leading cd. Only when working_dir is missing is
the cd applied, from the repo root. Outside paths and parent traversal are
ignored.

Only what the model saw counts (OpenHands SDK 85ecfd9):
- Terminal output is stored in full, but the model receives a 30,000-character
  string (prefix + text + suffix + working-dir and exit-code lines) whose middle
  is cut out. Lines fully inside its first and last 14,000 characters count,
  a margin below the SDK's ~14,900. Output that overflowed tmux's scrollback
  (`[Previous command outputs are truncated.` in metadata.prefix) has unknown
  line positions and is skipped.
- The file editor cuts the middle of a view first and numbers the lines
  afterwards, so the lines after the clip notice are labeled as if nothing was
  removed. The head counts through the line holding the notice. The tail is the
  last lines of the viewed range and is mapped to their real numbers using
  `line_count(path)` (the file's length at base_commit). Without it, or if the
  model edited that file earlier in the run, the tail is dropped.
Duplicates are removed without a token budget. Scoring re-reads content at
base_commit.
"""

from __future__ import annotations

import json
import posixpath
import re
import shlex
from collections.abc import Callable
from pathlib import Path

from cvc.bundle import Span, dedupe_ranked

TERMINAL_LIMIT = 30_000   # MAX_CMD_OUTPUT_SIZE in the SDK's terminal tool
TERMINAL_VISIBLE = 14_000  # head and tail characters counted as seen
TERMINAL_SLACK = 500       # unknown metadata lines (e.g. interpreter path)
TMUX_OVERFLOW = '[Previous command outputs are truncated.'
CLIP_NOTICE = '<response clipped>'
EDITS = {'create', 'str_replace', 'insert', 'undo_edit'}

LineCount = Callable[[str], 'int | None']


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
    return '\n'.join(c.get('text', '') for c in observation.get('content') or []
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


def _numbered(lines: list[str]) -> list[tuple[int, int, str]]:
    """(index in lines, label, text after the tab) for each `   N\\t...` line."""
    return [(i, int(m.group(1)), m.group(2)) for i, line in enumerate(lines)
            if (m := re.match(r'^\s*(\d+)\t(.*)$', line))]


def _lines(text: str) -> list[str]:
    lines = text.split('\n')
    if lines and lines[-1] == '':
        lines.pop()
    return lines


def _terminal_visible(lines: list[str], metadata: dict) -> list[bool] | None:
    """Which output lines the model saw in full; None if positions are unknown."""
    prefix = metadata.get('prefix') or ''
    if TMUX_OVERFLOW in prefix:
        return None
    text_len = sum(len(line) + 1 for line in lines)
    total = len(prefix) + text_len + len(metadata.get('suffix') or '')
    if metadata.get('working_dir'):
        total += len(f"\n[Current working directory: {metadata['working_dir']}]")
    if metadata.get('py_interpreter_path'):
        total += len(f"\n[Python interpreter: {metadata['py_interpreter_path']}]")
    if metadata.get('exit_code', 0) != -1:
        total += len(f"\n[Command finished with exit code {metadata.get('exit_code', 0)}]")
    if total <= TERMINAL_LIMIT - TERMINAL_SLACK:
        return [True] * len(lines)
    visible, start = [], len(prefix)
    for line in lines:
        end = start + len(line)
        visible.append(end <= TERMINAL_VISIBLE or start >= total - TERMINAL_VISIBLE)
        start = end + 1
    return visible


def _terminal(action: dict, observation: dict) -> list[Span]:
    try:
        args = shlex.split(action.get('command') or '')
    except ValueError:
        return []
    metadata = observation.get('metadata') or {}
    cwd = metadata.get('working_dir') or ''
    if len(args) >= 4 and args[0] == 'cd' and args[2] == '&&':
        if not cwd:  # working_dir already includes the cd when it is recorded
            cwd = posixpath.normpath(args[1])
        args = args[3:]
    if not args or any(re.search(r'[|;&<>`\n]|\$\(', arg) for arg in args):
        return []
    text = _text(observation)
    if any(marker in text.lower() for marker in ('[output clipped', '[output truncated', CLIP_NOTICE)):
        return []
    lines = _lines(text)
    visible = _terminal_visible(lines, metadata)
    if visible is None:
        return []
    name, rest = args[0], args[1:]
    start, limit = 1, len(lines)
    if name == 'cat':
        if len(rest) == 2 and rest[0] == '-n':
            return _ranges(_relative(rest[1], cwd), [n for i, n, _ in _numbered(lines) if visible[i]])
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
    return _ranges(_relative(rest[-1], cwd), [start + i for i in range(count) if visible[i]])


def _view(action: dict, observation: dict, line_count: LineCount | None, edited: set[str]) -> list[Span]:
    path = _relative(action.get('path') or '')
    numbered = _numbered(_lines(_text(observation)))
    clip = next((k for k, (_, _, text) in enumerate(numbered) if CLIP_NOTICE in text), None)
    if clip is None:
        return _ranges(path, [n for _, n, _ in numbered])
    head = [n for _, n, _ in numbered[:clip + 1]]
    tail = numbered[clip + 1:]
    view_range = action.get('view_range')
    if not view_range and tail and tail[-1][2] == '':
        tail = tail[:-1]  # the empty string after a whole file's final newline
    n_lines = line_count(path) if (path and line_count and path not in edited) else None
    if not tail or n_lines is None:
        return _ranges(path, head)
    end = n_lines
    if view_range and len(view_range) == 2 and isinstance(view_range[1], int) and 0 < view_range[1] < n_lines:
        end = view_range[1]
    first = end - len(tail) + 1
    if first <= head[-1]:
        return _ranges(path, head)  # inconsistent with the file length; keep only the head
    return _ranges(path, head + list(range(first, end + 1)))


def viewed_spans(traj_path: Path, line_count: LineCount | None = None) -> list[Span]:
    """Return repo-relative ranges the model actually saw, deduplicated, unbudgeted.

    Accept a native history list or a JSON object with a `history` list, including
    the T6 fixture. Invalid top-level schemas raise ValueError. Unknown events
    and observations without a matching action are ignored. `line_count(path)`
    gives a repo-relative file's length at base_commit (None if unknown); it is
    needed only to place the tail of a clipped file-editor view.
    """
    document = json.loads(Path(traj_path).read_text())
    history = document.get('history') if isinstance(document, dict) else document
    if not isinstance(history, list):
        raise ValueError('trajectory must contain a history list')
    actions = {}
    edited: set[str] = set()
    spans = []
    for event in history:
        if not isinstance(event, dict):
            continue
        if event.get('kind') == 'ActionEvent':
            actions[event.get('id')] = event.get('action') or {}
        elif event.get('kind') == 'ObservationEvent':
            action = actions.get(event.get('action_id'), {})
            observation = event.get('observation') or {}
            if observation.get('is_error') or observation.get('timeout'):
                continue
            if action.get('kind') == 'FileEditorAction':
                if action.get('command') == 'view':
                    spans.extend(_view(action, observation, line_count, edited))
                elif action.get('command') in EDITS and (path := _relative(action.get('path') or '')):
                    edited.add(path)
            elif action.get('kind') == 'TerminalAction':
                exit_code = observation.get('exit_code')
                if exit_code is None:
                    exit_code = (observation.get('metadata') or {}).get('exit_code')
                if exit_code == 0:
                    spans.extend(_terminal(action, observation))
    return dedupe_ranked(spans)
