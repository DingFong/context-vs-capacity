"""Write a queue file for grid.sh with the order of conditions balanced across tasks.

    python3 infra/gcp/stage2-grid/make_queue.py 4b tool oracle-loc codescout oracle > runs/stage2/queue.txt

Every task's conditions run back to back, so they share the VM, the server job and the hour.
The order within a task rotates through a Williams design: with four conditions, each one is
first, second, third and last equally often, and follows each other condition equally often.
Whatever the first run of a task pays (cold image, cold disk cache) is then spread evenly.
A condition without that task in its `instances.txt` is skipped for that task.
"""

import sys
from pathlib import Path


def williams(n: int) -> list[list[int]]:
    """Rows of a Williams design: a Latin square that is also balanced for the preceding item (even n)."""
    first = [0]
    low, high = 1, n - 1
    while len(first) < n:
        first.append(low)
        low += 1
        if len(first) < n:
            first.append(high)
            high -= 1
    return [[(x + shift) % n for x in first] for shift in range(n)]


def main() -> None:
    solver, conditions = sys.argv[1], sys.argv[2:]
    if solver not in ("4b", "30b") or not conditions or (len(conditions) % 2 and len(conditions) != 1):
        sys.exit("usage: make_queue.py <4b|30b> <one condition, or an even number of them>")
    root = Path("runs/stage2")
    ids = {c: [x.strip() for x in (root / c / "instances.txt").read_text().splitlines() if x.strip()] for c in conditions}
    tasks = max(ids.values(), key=len)
    for c in conditions:
        if not set(ids[c]) <= set(tasks):
            sys.exit(f"{c} has tasks that the longest list lacks")
    rows = williams(len(conditions))
    for k, task in enumerate(tasks):
        for i in rows[k % len(rows)]:
            if task in ids[conditions[i]]:
                print(solver, conditions[i], task)


if __name__ == "__main__":
    main()
