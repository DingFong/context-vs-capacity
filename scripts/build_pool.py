"""Write data/pool.jsonl (all pool tasks) and data/subset50.jsonl (Stage 2 subset) as IssueInput rows."""

from pathlib import Path

from cvc.tasks import load_pool, select_subset, write_issues

DATA = Path(__file__).resolve().parent.parent / "data"

if __name__ == "__main__":
    pool = load_pool()
    write_issues(DATA / "pool.jsonl", [t.issue for t in pool])
    write_issues(DATA / "subset50.jsonl", [t.issue for t in select_subset(pool, 50, seed=0)])
    print(f"pool={len(pool)} subset=50 -> {DATA}")
