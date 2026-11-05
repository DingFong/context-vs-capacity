import json
from pathlib import Path

import pytest

from cvc.bundle import Span
from cvc.trajectories import viewed_spans


def trajectory(tmp_path, action, text, *, error=False, exit_code=0):
    observation = {'content': [{'type': 'text', 'text': text}], 'is_error': error,
                   'exit_code': exit_code, 'metadata': {'working_dir': '/testbed'}}
    path = tmp_path / 'traj.json'
    path.write_text(json.dumps({'history': [
        {'kind': 'ActionEvent', 'id': 'a', 'action': action},
        {'kind': 'ObservationEvent', 'action_id': 'a', 'observation': observation},
    ]}))
    return path


def test_extracts_file_views(tmp_path):
    path = trajectory(tmp_path, {'kind': 'FileEditorAction', 'command': 'view',
                      'path': '/testbed/pkg/a.py'}, 'Here is the file:\n     1\tone\n     2\t\n     3\tthree\n')
    assert viewed_spans(path) == [Span('pkg/a.py', 1, 3)]


@pytest.mark.parametrize('error,exit_code', [(True, 0), (False, 1)])
def test_ignores_failed_commands(tmp_path, error, exit_code):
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
    ("rg -n 'needle' pkg", 'pkg/a.py:4:needle\npkg/a.py:9:needle\npkg/b.py:2:needle\n',
     [Span('pkg/a.py', 4, 4), Span('pkg/a.py', 9, 9), Span('pkg/b.py', 2, 2)]),
    ("rg -n 'needle' pkg/a.py", '4:needle\n5:needle\n', [Span('pkg/a.py', 4, 5)]),
    ('cat pkg/a.py | head -2', 'a\nb\n', []),
    ('echo cat pkg/a.py', 'cat pkg/a.py\n', []),
    ('cat /etc/passwd', 'root\n', []),
    ('cat ../private.py', 'secret\n', []),
])
def test_shell_reads(tmp_path, command, output, expected):
    path = trajectory(tmp_path, {'kind': 'TerminalAction', 'command': command}, output)
    assert viewed_spans(path) == expected


def test_cd_resolves_relative_reads(tmp_path):
    path = trajectory(tmp_path, {'kind': 'TerminalAction', 'command': 'cd /testbed/pkg && cat a.py'}, 'a\nb\n')
    assert viewed_spans(path) == [Span('pkg/a.py', 1, 2)]


def test_views_count_only_visible_numbered_lines(tmp_path):
    path = trajectory(tmp_path, {'kind': 'FileEditorAction', 'command': 'view', 'path': '/testbed/a.py'},
                      '  1\ta\n[output clipped]\n  8\th\n  9\ti\n')
    assert viewed_spans(path) == [Span('a.py', 1, 1), Span('a.py', 8, 9)]


def test_ignores_edits_and_unpaired_actions(tmp_path):
    path = trajectory(tmp_path, {'kind': 'FileEditorAction', 'command': 'str_replace', 'path': '/testbed/a.py'}, '  1\ta\n')
    assert viewed_spans(path) == []
    path.write_text(json.dumps({'history': [{'kind': 'ActionEvent', 'id': 'a', 'action': {'kind': 'TerminalAction', 'command': 'cat a.py'}}]}))
    assert viewed_spans(path) == []


def test_real_fixture_deduplicates_views():
    path = Path(__file__).parent / 'fixtures' / 'openhands_traj.json'
    assert viewed_spans(path) == [Span('sympy/functions/elementary/complexes.py', 1, 480)]


def test_rg_single_file_content_can_contain_numeric_colons(tmp_path):
    path = trajectory(tmp_path, {'kind': 'TerminalAction', 'command': "rg -n '12' pkg/a.py"}, '4:12:needle\n')
    assert viewed_spans(path) == [Span('pkg/a.py', 4, 4)]


def test_does_not_guess_clipped_plain_output(tmp_path):
    path = trajectory(tmp_path, {'kind': 'TerminalAction', 'command': 'cat a.py'}, 'a\n[output clipped]\nz\n')
    assert viewed_spans(path) == []


def test_failed_metadata_exit_code_is_ignored(tmp_path):
    path = trajectory(tmp_path, {'kind': 'TerminalAction', 'command': 'cat a.py'}, 'partial\n')
    document = json.loads(path.read_text())
    observation = document['history'][1]['observation']
    del observation['exit_code']
    observation['metadata']['exit_code'] = 1
    path.write_text(json.dumps(document))
    assert viewed_spans(path) == []


def test_relative_cd_from_workspace_enters_repo_root(tmp_path):
    path = trajectory(tmp_path, {'kind': 'TerminalAction', 'command': 'cd sympy && cat a.py'}, 'a\n')
    document = json.loads(path.read_text())
    document['history'][1]['observation']['metadata']['working_dir'] = '/workspace'
    path.write_text(json.dumps(document))
    assert viewed_spans(path) == [Span('a.py', 1, 1)]
