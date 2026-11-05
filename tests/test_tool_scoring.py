import importlib.util
import json
from pathlib import Path

from cvc.bundle import Span
from cvc.tasks import IssueInput, Task

spec = importlib.util.spec_from_file_location('pack_and_score', Path(__file__).parents[1] / 'scripts' / 'pack_and_score.py')
runner = importlib.util.module_from_spec(spec)
spec.loader.exec_module(runner)


def test_tool_row_is_unbudgeted_and_uses_base_source(tmp_path):
    repo = tmp_path / 'repo'
    repo.mkdir()
    (repo / 'a.py').write_text('source code\n' * 5000)
    traj = tmp_path / 'traj.json'
    traj.write_text(json.dumps({'instance_id': 'org__repo-1', 'history': [
        {'kind': 'ActionEvent', 'id': 'a', 'action': {'kind': 'TerminalAction', 'command': 'cat /testbed/a.py'}},
        {'kind': 'ObservationEvent', 'action_id': 'a', 'observation': {
            'is_error': False, 'exit_code': 0, 'content': [{'type': 'text', 'text': 'observed\n' * 5000}]}},
    ]}))
    issue = IssueInput('cb-1', 'org__repo-1', 'org/repo', 'unused', 'base', 'issue')
    task = Task(issue, [Span('a.py', 1, 5000)], '')
    row = runner.score_tool_row(task, 'solver-small', traj, repo, lambda text: len(text.split()))
    assert row['method'] == 'tool' and row['solver'] == 'solver-small'
    assert row['budget_tokens'] is None and row['budget_matched'] is False
    assert row['label'] == 'tool (unbudgeted)'
    assert row['n_tokens'] > 8192
    assert row['line']['recall'] == 1 and row['line']['precision'] == 1
    assert row['n_tokens'] == 10002  # base source, not the trajectory's text


def test_summary_keeps_solvers_separate(tmp_path):
    rows = [{'solver': solver, 'file': {'f1': f1}, 'line': {'f1': f1},
             'useful_per_token': f1, 'n_tokens': 9000}
            for solver, f1 in [('small', 0.25), ('large', 0.75)]]
    summaries = runner.summarize_tool_rows(rows)
    assert [(s['solver'], s['line_f1_mean']) for s in summaries] == [('large', 0.75), ('small', 0.25)]
    assert all(s['label'] == 'tool (unbudgeted)' and s['budget_matched'] is False for s in summaries)


def test_manifest_cli_writes_labeled_rows_and_per_solver_csv(tmp_path, monkeypatch):
    import csv
    import sys
    from contextlib import contextmanager
    from types import SimpleNamespace

    repo = tmp_path / 'repo'
    repo.mkdir()
    (repo / 'a.py').write_text('one\ntwo\n')
    traj = tmp_path / 'traj.json'
    traj.write_text(json.dumps({'history': [
        {'kind': 'ActionEvent', 'id': 'a', 'action': {'kind': 'TerminalAction', 'command': 'cat /testbed/a.py'}},
        {'kind': 'ObservationEvent', 'action_id': 'a', 'observation': {
            'is_error': False, 'exit_code': 0, 'content': [{'type': 'text', 'text': 'one\ntwo\n'}]}},
    ]}))
    task = Task(IssueInput('cb-1', 'org__repo-1', 'org/repo', 'unused', 'base', 'issue'), [Span('a.py', 1, 2)], '')
    monkeypatch.setattr(runner, 'load_pool', lambda: [task])

    @contextmanager
    def checkout(*args):
        yield repo

    monkeypatch.setattr(runner, 'repo_at', checkout)
    monkeypatch.setitem(sys.modules, 'transformers', SimpleNamespace(AutoTokenizer=SimpleNamespace(
        from_pretrained=lambda name: SimpleNamespace(encode=lambda text, **kw: text.split()))))
    manifest = tmp_path / 'manifest.jsonl'
    manifest.write_text(''.join(json.dumps({'instance_id': 'org__repo-1', 'solver': solver,
                        'trajectory': 'traj.json'}) + '\n' for solver in ['small', 'large']))
    out, summary = tmp_path / 'scores.jsonl', tmp_path / 'summary.csv'
    runner.main(['--tool-manifest', str(manifest), '--repos-dir', str(tmp_path / 'cache'),
                 '--out', str(out), '--summary', str(summary)])
    rows = [json.loads(line) for line in out.read_text().splitlines()]
    assert {r['solver'] for r in rows} == {'small', 'large'}
    assert all(r['budget_tokens'] is None and not r['budget_matched'] for r in rows)
    with summary.open() as stream:
        summaries = list(csv.DictReader(stream))
    assert len(summaries) == 2
    assert all(r['label'] == 'tool (unbudgeted)' for r in summaries)
