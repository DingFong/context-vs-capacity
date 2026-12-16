import importlib.util
import json
from contextlib import contextmanager
from pathlib import Path

import pytest

from cvc.bundle import Span
from cvc.tasks import IssueInput, Task
from cvc.tool_scoring import score_tool_row, summarize_tool_rows

spec = importlib.util.spec_from_file_location('score_tool', Path(__file__).parents[1] / 'scripts' / 'score_tool.py')
cli = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cli)

TASK = Task(IssueInput('cb-1', 'org__repo-1', 'org/repo', 'unused', 'base', 'issue'), [Span('a.py', 1, 2)], '')


def write_traj(path, command, text):
    path.write_text(json.dumps({'history': [
        {'kind': 'ActionEvent', 'id': 'a', 'action': {'kind': 'TerminalAction', 'command': command}},
        {'kind': 'ObservationEvent', 'action_id': 'a', 'observation': {
            'is_error': False, 'exit_code': 0, 'content': [{'type': 'text', 'text': text}]}},
    ]}))
    return path


def test_tool_row_is_unbudgeted_and_uses_base_source(tmp_path):
    repo = tmp_path / 'repo'
    repo.mkdir()
    (repo / 'a.py').write_text('source code\n' * 5000)
    traj = tmp_path / 'traj.json'
    traj.write_text(json.dumps({'instance_id': 'org__repo-1', 'history': [
        {'kind': 'ActionEvent', 'id': 'a', 'action': {'kind': 'FileEditorAction', 'command': 'view', 'path': '/testbed/a.py'}},
        {'kind': 'ObservationEvent', 'action_id': 'a', 'observation': {
            'is_error': False, 'content': [{'type': 'text', 'text': ''.join(f'{i:6}\tobserved\n' for i in range(1, 5001))}]}},
    ]}))
    task = Task(TASK.issue, [Span('a.py', 1, 5000)], '')
    row = score_tool_row(task, 'solver-small', traj, repo, lambda text: len(text.split()))
    assert row['method'] == 'tool' and row['solver'] == 'solver-small'
    assert row['budget_tokens'] is None and row['budget_matched'] is False
    assert row['label'] == 'tool (unbudgeted)'
    assert row['n_tokens'] > 8192
    assert row['line']['recall'] == 1 and row['line']['precision'] == 1
    assert row['n_tokens'] == 10002  # base source, not the trajectory's text


def test_tool_row_maps_a_clipped_view_with_the_base_file_length(tmp_path):
    repo = tmp_path / 'repo'
    repo.mkdir()
    (repo / 'a.py').write_text(''.join(f'line {i}\n' for i in range(1, 1001)))
    view = "Here's the result of running `cat -n` on a.py:\n" + ''.join(
        f'{i:6}\t{t}\n' for i, t in enumerate(['l1', 'l2', 'l3', 'p<response clipped>x', 'l998', 'l999', 'l1000', ''], 1))
    traj = tmp_path / 'traj.json'
    traj.write_text(json.dumps({'history': [
        {'kind': 'ActionEvent', 'id': 'a', 'action': {'kind': 'FileEditorAction', 'command': 'view', 'path': '/testbed/a.py'}},
        {'kind': 'ObservationEvent', 'action_id': 'a', 'observation': {'is_error': False, 'content': [{'type': 'text', 'text': view}]}},
    ]}))
    task = Task(TASK.issue, [Span('a.py', 998, 1000)], '')
    row = score_tool_row(task, 'solver', traj, repo, lambda text: len(text.split()))
    assert row['line']['recall'] == 1
    assert row['viewed_spans'] == 2


def test_summary_keeps_solvers_separate_and_reports_recall(tmp_path):
    rows = [{'solver': solver, 'file': {'f1': f1, 'recall': r}, 'line': {'f1': f1, 'recall': r},
             'useful_per_token': f1, 'n_tokens': 9000}
            for solver, f1, r in [('small', 0.25, 0.5), ('large', 0.75, 1.0)]]
    summaries = summarize_tool_rows(rows)
    assert [(s['solver'], s['line_f1_mean']) for s in summaries] == [('large', 0.75), ('small', 0.25)]
    assert [(s['file_recall_mean'], s['line_recall_mean']) for s in summaries] == [(1.0, 1.0), (0.5, 0.5)]
    assert all({'file_recall_ci_low', 'file_recall_ci_high', 'line_recall_ci_low', 'line_recall_ci_high'} <= set(s)
               for s in summaries)
    assert all(s['label'] == 'tool (unbudgeted)' and s['budget_matched'] is False for s in summaries)


def fake_env(monkeypatch, tmp_path, repo):
    import sys
    from types import SimpleNamespace
    checkouts = []

    @contextmanager
    def checkout(*args):
        checkouts.append(args)
        yield repo

    monkeypatch.setattr(cli, 'load_pool', lambda: [TASK])
    monkeypatch.setattr(cli, 'repo_at', checkout)
    monkeypatch.setitem(sys.modules, 'transformers', SimpleNamespace(AutoTokenizer=SimpleNamespace(
        from_pretrained=lambda name: SimpleNamespace(encode=lambda text, **kw: text.split()))))
    return checkouts


def test_manifest_cli_writes_labeled_rows_and_per_solver_csv(tmp_path, monkeypatch):
    import csv
    repo = tmp_path / 'repo'
    repo.mkdir()
    (repo / 'a.py').write_text('one\ntwo\n')
    write_traj(tmp_path / 'traj.json', 'cat /testbed/a.py', 'one\ntwo\n')
    fake_env(monkeypatch, tmp_path, repo)
    manifest = tmp_path / 'manifest.jsonl'
    manifest.write_text(''.join(json.dumps({'instance_id': 'org__repo-1', 'solver': solver,
                        'trajectory': 'traj.json'}) + '\n' for solver in ['small', 'large']))
    out, summary = tmp_path / 'scores.jsonl', tmp_path / 'summary.csv'
    cli.main(['--tool-manifest', str(manifest), '--repos-dir', str(tmp_path / 'cache'),
              '--out', str(out), '--summary', str(summary)])
    rows = [json.loads(line) for line in out.read_text().splitlines()]
    assert {r['solver'] for r in rows} == {'small', 'large'}
    assert all(r['budget_tokens'] is None and not r['budget_matched'] for r in rows)
    with summary.open() as stream:
        summaries = list(csv.DictReader(stream))
    assert len(summaries) == 2
    assert all(r['label'] == 'tool (unbudgeted)' for r in summaries)


@pytest.mark.parametrize('entry', [
    {'instance_id': 'not-in-pool', 'solver': 's', 'trajectory': 'traj.json'},
    {'instance_id': 'org__repo-1', 'solver': 's', 'trajectory': 'missing.json'},
])
def test_bad_manifest_entry_fails_before_any_checkout(tmp_path, monkeypatch, entry):
    repo = tmp_path / 'repo'
    repo.mkdir()
    write_traj(tmp_path / 'traj.json', 'cat /testbed/a.py', 'one\n')
    checkouts = fake_env(monkeypatch, tmp_path, repo)
    manifest = tmp_path / 'manifest.jsonl'
    good = {'instance_id': 'org__repo-1', 'solver': 'first', 'trajectory': 'traj.json'}
    manifest.write_text(json.dumps(good) + '\n' + json.dumps(entry) + '\n')
    with pytest.raises(SystemExit):
        cli.main(['--tool-manifest', str(manifest), '--repos-dir', str(tmp_path / 'cache'),
                  '--out', str(tmp_path / 'o.jsonl'), '--summary', str(tmp_path / 's.csv')])
    assert checkouts == []
    assert not (tmp_path / 'o.jsonl').exists()
