import json
from pathlib import Path

import pytest

from cvc.bundle import Span
from cvc.trajectories import viewed_spans

NOTICE = ('<response clipped><NOTE>Due to the max output limit, only part of this file has been '
          'shown to you.</NOTE>')


def trajectory(tmp_path, action, text, *, error=False, exit_code=0, metadata=None):
    observation = {'content': [{'type': 'text', 'text': text}], 'is_error': error,
                   'exit_code': exit_code,
                   'metadata': {'working_dir': '/testbed'} if metadata is None else metadata}
    path = tmp_path / 'traj.json'
    path.write_text(json.dumps({'history': [
        {'kind': 'ActionEvent', 'id': 'a', 'action': action},
        {'kind': 'ObservationEvent', 'action_id': 'a', 'observation': observation},
    ]}))
    return path


def history(tmp_path, *pairs):
    events = []
    for i, (action, observation) in enumerate(pairs):
        events.append({'kind': 'ActionEvent', 'id': str(i), 'action': action})
        events.append({'kind': 'ObservationEvent', 'action_id': str(i), 'observation': observation})
    path = tmp_path / 'traj.json'
    path.write_text(json.dumps({'history': events}))
    return path


def test_extracts_file_views(tmp_path):
    path = trajectory(tmp_path, {'kind': 'FileEditorAction', 'command': 'view',
                      'path': '/testbed/pkg/a.py'}, 'Here is the file:\n     1\tone\n     2\t\n     3\tthree\n')
    assert viewed_spans(path) == [Span('pkg/a.py', 1, 3)]


@pytest.mark.parametrize('error,exit_code', [(True, 0), (False, 1), (False, None)])
def test_ignores_failed_or_unknown_commands(tmp_path, error, exit_code):
    path = trajectory(tmp_path, {'kind': 'TerminalAction', 'command': 'cat pkg/a.py'},
                      'partial\noutput\n', error=error, exit_code=exit_code)
    assert viewed_spans(path) == []


@pytest.mark.parametrize('command,output,expected', [
    ('cat pkg/a.py', 'a\nb\nc\n', [Span('pkg/a.py', 1, 3)]),
    ('cat -n pkg/a.py', '     1\ta\n     2\tb\n', [Span('pkg/a.py', 1, 2)]),
    ("sed -n '5,9p' pkg/a.py", 'a\nb\n', [Span('pkg/a.py', 5, 6)]),
    ("sed -n '7p' pkg/a.py", 'x\n', [Span('pkg/a.py', 7, 7)]),
    ('head -n 2 pkg/a.py', 'a\nb\n', [Span('pkg/a.py', 1, 2)]),
    ('head -2 pkg/a.py', 'a\nb\n', [Span('pkg/a.py', 1, 2)]),
    ('head pkg/a.py', 'a\nb\n', [Span('pkg/a.py', 1, 2)]),
    # Search output is metadata, not a read (ContextBench); rg and grep are not counted.
    ("rg -n 'needle' pkg", 'pkg/a.py:4:needle\npkg/a.py:9:needle\npkg/b.py:2:needle\n', []),
    ("rg -n 'needle' pkg/a.py", '4:needle\n5:needle\n', []),
    ("grep -n 'needle' pkg/a.py", '4:needle\n', []),
    ('cat pkg/a.py | head -2', 'a\nb\n', []),
    ('echo cat pkg/a.py', 'cat pkg/a.py\n', []),
    ('cat /etc/passwd', 'root\n', []),
    ('cat ../private.py', 'secret\n', []),
])
def test_shell_reads(tmp_path, command, output, expected):
    path = trajectory(tmp_path, {'kind': 'TerminalAction', 'command': command}, output)
    assert viewed_spans(path) == expected


def test_cd_is_not_applied_twice(tmp_path):
    # The SDK records working_dir after the command ran, so it already includes the cd.
    path = trajectory(tmp_path, {'kind': 'TerminalAction', 'command': 'cd pkg && cat a.py'}, 'a\nb\n',
                      metadata={'working_dir': '/testbed/pkg'})
    assert viewed_spans(path) == [Span('pkg/a.py', 1, 2)]


def test_relative_cd_from_workspace_enters_repo_root(tmp_path):
    path = trajectory(tmp_path, {'kind': 'TerminalAction', 'command': 'cd sympy && cat sympy/core/basic.py'},
                      'a\n', metadata={'working_dir': '/workspace/sympy'})
    assert viewed_spans(path) == [Span('sympy/core/basic.py', 1, 1)]


def test_cd_applies_when_working_dir_is_missing(tmp_path):
    for metadata in ({}, {'working_dir': None}):
        path = trajectory(tmp_path, {'kind': 'TerminalAction', 'command': 'cd pkg && cat a.py'}, 'a\n',
                          metadata=metadata)
        assert viewed_spans(path) == [Span('pkg/a.py', 1, 1)]


def test_workspace_relative_path_drops_repo_folder(tmp_path):
    path = trajectory(tmp_path, {'kind': 'TerminalAction', 'command': 'cat sympy/sympy/core/basic.py'},
                      'a\n', metadata={'working_dir': '/workspace'})
    assert viewed_spans(path) == [Span('sympy/core/basic.py', 1, 1)]


def test_long_terminal_output_counts_only_what_the_model_saw(tmp_path):
    # 3,000 lines of 20 characters = 60,000 characters; the SDK sends the model the
    # head and tail of a 30,000-character string. Lines fully inside the first and
    # last 14,000 characters count. The string the SDK cuts is the text plus
    # "\n[Current working directory: /testbed]" (38) and
    # "\n[Command finished with exit code 0]" (36): 60,074 characters.
    # Head: line i ends at 20(i-1)+19 <= 14,000 -> i <= 700.
    # Tail: line i starts at 20(i-1) >= 60,074 - 14,000 -> i >= 2,305.
    text = ''.join('x' * 19 + '\n' for _ in range(3000))
    path = trajectory(tmp_path, {'kind': 'TerminalAction', 'command': 'cat pkg/a.py'}, text,
                      metadata={'working_dir': '/testbed', 'exit_code': 0, 'prefix': '', 'suffix': ''})
    assert viewed_spans(path) == [Span('pkg/a.py', 1, 700), Span('pkg/a.py', 2305, 3000)]


def test_output_that_overflowed_tmux_is_skipped(tmp_path):
    prefix = '[Previous command outputs are truncated. Showing the last 10 lines of the output below.]\n'
    path = trajectory(tmp_path, {'kind': 'TerminalAction', 'command': 'cat a.py'}, 'y\nz\n',
                      metadata={'working_dir': '/testbed', 'prefix': prefix})
    assert viewed_spans(path) == []


def test_does_not_guess_clipped_plain_output(tmp_path):
    path = trajectory(tmp_path, {'kind': 'TerminalAction', 'command': 'cat a.py'}, 'a\n[output clipped]\nz\n')
    assert viewed_spans(path) == []


def test_failed_metadata_exit_code_is_ignored(tmp_path):
    path = trajectory(tmp_path, {'kind': 'TerminalAction', 'command': 'cat a.py'}, 'partial\n',
                      exit_code=None, metadata={'working_dir': '/testbed', 'exit_code': 1})
    assert viewed_spans(path) == []


def test_views_count_only_visible_numbered_lines(tmp_path):
    path = trajectory(tmp_path, {'kind': 'FileEditorAction', 'command': 'view', 'path': '/testbed/a.py'},
                      '  1\ta\n[output clipped]\n  8\th\n  9\ti\n')
    assert viewed_spans(path) == [Span('a.py', 1, 1), Span('a.py', 8, 9)]


def clipped_view(start, head, tail, *, trailing_newline):
    """Editor output as the SDK builds it: cut the middle, then number every line."""
    lines = [f'h{i}' for i in range(head - 1)] + ['partial' + NOTICE + 'rest'] + [f't{i}' for i in range(tail)]
    if trailing_newline:
        lines.append('')
    return "Here's the result of running `cat -n` on a.py:\n" + ''.join(
        f'{start + i:6}\t{line}\n' for i, line in enumerate(lines))


def test_clipped_whole_file_view_maps_the_tail_to_real_lines(tmp_path):
    # Whole-file view of a 1,000-line file: labels 1-3 are real, label 4 holds the
    # clip, labels 5-7 are the file's last three lines, label 8 is the empty
    # string after the final newline.
    path = trajectory(tmp_path, {'kind': 'FileEditorAction', 'command': 'view', 'path': '/testbed/a.py'},
                      clipped_view(1, 4, 3, trailing_newline=True))
    assert viewed_spans(path, line_count=lambda p: 1000) == [Span('a.py', 1, 4), Span('a.py', 998, 1000)]
    assert viewed_spans(path) == [Span('a.py', 1, 4)]  # unknown length: tail dropped


def test_clipped_range_view_maps_the_tail_to_the_range_end(tmp_path):
    path = trajectory(tmp_path, {'kind': 'FileEditorAction', 'command': 'view', 'path': '/testbed/a.py',
                                 'view_range': [100, 500]}, clipped_view(100, 4, 3, trailing_newline=False))
    assert viewed_spans(path, line_count=lambda p: 1000) == [Span('a.py', 100, 103), Span('a.py', 498, 500)]
    path = trajectory(tmp_path, {'kind': 'FileEditorAction', 'command': 'view', 'path': '/testbed/a.py',
                                 'view_range': [100, -1]}, clipped_view(100, 4, 3, trailing_newline=False))
    assert viewed_spans(path, line_count=lambda p: 1000) == [Span('a.py', 100, 103), Span('a.py', 998, 1000)]


def test_clipped_view_after_an_edit_drops_the_tail(tmp_path):
    ok = {'is_error': False, 'content': [{'type': 'text', 'text': 'edited'}]}
    view = {'is_error': False, 'content': [{'type': 'text', 'text': clipped_view(1, 4, 3, trailing_newline=True)}]}
    path = history(tmp_path,
                   ({'kind': 'FileEditorAction', 'command': 'str_replace', 'path': '/testbed/a.py'}, ok),
                   ({'kind': 'FileEditorAction', 'command': 'view', 'path': '/testbed/a.py'}, view))
    assert viewed_spans(path, line_count=lambda p: 1000) == [Span('a.py', 1, 4)]


def test_ignores_edits_and_unpaired_actions(tmp_path):
    path = trajectory(tmp_path, {'kind': 'FileEditorAction', 'command': 'str_replace', 'path': '/testbed/a.py'}, '  1\ta\n')
    assert viewed_spans(path) == []
    path.write_text(json.dumps({'history': [{'kind': 'ActionEvent', 'id': 'a', 'action': {'kind': 'TerminalAction', 'command': 'cat a.py'}}]}))
    assert viewed_spans(path) == []


def test_real_fixture_maps_the_clipped_tail():
    # complexes.py has 1,181 lines at the G1 base commit. The view is clipped at
    # label 243; labels 244-479 are the file's last 236 lines (946-1181).
    path = Path(__file__).parent / 'fixtures' / 'openhands_traj.json'
    complexes = 'sympy/functions/elementary/complexes.py'
    assert viewed_spans(path, line_count=lambda p: 1181) == [Span(complexes, 1, 243), Span(complexes, 946, 1181)]
    assert viewed_spans(path) == [Span(complexes, 1, 243)]
