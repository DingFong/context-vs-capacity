import pytest

SOLVERS = ["Qwen/Qwen3-4B-Instruct-2507", "Qwen/Qwen3-Coder-30B-A3B-Instruct"]

SNIPPET = (
    "def merge_intervals(intervals):\n"
    "    \"\"\"Merge overlapping [start, end] pairs; keeps input order stable.\"\"\"\n"
    "    out = []\n"
    "    for lo, hi in sorted(intervals):\n"
    "        if out and lo <= out[-1][1] + 1:\n"
    "            out[-1][1] = max(out[-1][1], hi)\n"
    "        else:\n"
    "            out.append([lo, hi])\n"
    "    return out  # 中文註解 and émoji 🚀\n"
) * 7


@pytest.mark.network
def test_solver_tokenizers_match():
    from transformers import AutoTokenizer

    assert len(SNIPPET) >= 2000
    ids = [AutoTokenizer.from_pretrained(m).encode(SNIPPET) for m in SOLVERS]
    assert ids[0] == ids[1]
