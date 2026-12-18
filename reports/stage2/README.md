# Stage 2 · Repair results on 50 issues

With the issue and tools alone, the 4B solver fixed **7 of 50** issues and the 30B solver fixed **20 of 50**. Adding retrieved code gave 4B five or six fixes. The 30B solver fixed 20 with CodeScout and 20 with tools alone, but each configuration fixed four issues the other missed.

All eight configurations used the [same 50 issues](../../data/subset50.jsonl), with one attempt per configuration per issue. The official SWE-bench harness determines whether each submitted patch resolves the issue. See [the study design and settings](../../README.md#methods-and-setup) for the models and hardware.

| Report | What it answers |
|---|---|
| [4B results](summary-4b.md) | How do lexical search (BM25), semantic search and CodeScout compare with tools alone? What happens if we supply the known locations or code? |
| [30B results](summary-30b.md) | Does CodeScout improve on tools alone for the larger solver? |
| [Cost, performance gap and retrieval quality](questions.md) | Which configurations use less GPU time at a given success rate? How much of the gap between solvers does retrieval close? Does line or file recall predict a fix? |
| [Cost versus resolve rate](frontier.svg) | Where does each configuration fall relative to the measured cost frontier? |

![GPU-seconds per attempt versus resolve rate with 95% Wilson intervals. Both 30B configurations resolve 40% of issues at roughly 225 seconds per attempt.](frontier.svg)

## Reading the results

- **Summary columns.** The 4B and 30B tables report mean input tokens, output tokens, steps, wall time, tool time and other time per attempt. The status column counts attempts by stop reason. A run that ends with `ok` can still leave the issue unresolved.
- **GPU time** includes solver time and the [L40S retrieval measurements](../stage1/retime-l40s-50/) for semantic search and CodeScout. CPU retrieval costs zero GPU-seconds. Time per fix includes unsuccessful attempts in the numerator. The eight configurations account for 12.7 GPU-hours. The separate GB·s measure multiplies the estimated solver memory footprint by solver time and excludes retrieval.
- **The frontier** includes a configuration if no alternative achieves at least its success rate at equal or lower cost with a strict improvement in one measure. The gold-location and gold-code controls use reference answers, so they are excluded. The two 30B points nearly overlap. Their observed cost difference is small relative to the uncertainty in the [paired comparison](summary-30b.md).
- **Gap closed** is the gain over the 4B tool baseline divided by the difference between the two tool baselines. For example, the gold-code control closed 1 of the 13 additional fixes. All five 95% bootstrap intervals for the fraction of the gap closed include zero.
- **Cost differences** have their own intervals. For example, 4B semantic search used 766.6 more GPU-seconds per fix than tools alone (95% paired bootstrap interval of 9.5 to 4,952.1 seconds).
- **Recall correlations** are exploratory. The pooled row reuses each issue across methods, so its observations are dependent.
- **Run selection.** The [complete 30B CodeScout run](small/stage2-30b-codescout.cvc-dev-cpu.tgz) contributes 20/50 to the main comparison. An [earlier run](small/stage2-small.cvc-dev-cpu-2.tgz) stopped after 48 issues and fixed 19. On those 48 issues the complete run fixed 20. Both fixed 15, five were fixed only in the complete run and four only in the earlier run. We excluded the earlier run from all eight rows.
- **Evidence limits.** The [first host](small/stage2-small.cvc-dev-cpu.tgz) supplied 4B tool, BM25 and oracle-loc. The [second host](small/stage2-small.cvc-dev-cpu-2.tgz) supplied 4B CodeScout, semantic and oracle, plus 30B tool. Of 400 attempts, 291 have per-issue scorer reports. The other 109 were all 4B attempts and count as unresolved. For 53 we confirmed no scorable patch. The other 56 lack raw output to verify the cause. The complete 30B CodeScout archive has scores but lacks saved agent conversations, so we cannot independently check each prompt against its first message.
- **Reconstructed fields.** The second host's archive preserves 17 original records as `record.jsonl.before-rerecord`. Fifteen lacked token counts and two had their stop reason corrected. The [reconstruction script](https://github.com/DingFong/context-vs-capacity/blob/1e4e47120123a3834d561584cd667863d2508dfe/infra/gcp/stage2-grid/rerecord.py) rebuilt the records from OpenHands outputs, metrics and scorer summaries. Outcomes and GPU-seconds stayed the same.

## Verify from the repository root

Run this offline check with Python 3.12. It reads the three archives, checks the matched tasks and available scores, and prints the eight main rows and the separate repeat count. No model or GPU is required.

```bash
PYTHONPATH=src python3 -m cvc.reproduce
```

<details>
<summary>Rebuild the three detailed tables and SVG in a temporary directory</summary>

Use Bash, Git, tar and Python 3.12 in a full clone. The commands use the [analysis code and Stage 1 scores](https://github.com/DingFong/context-vs-capacity/tree/1e4e47120123a3834d561584cd667863d2508dfe/reports/stage2/inputs) from the experiment branch at commit `1e4e471`. If that commit is missing locally, Git fetches it. The run archives and timing files come from this checkout. The complete 30B CodeScout archive uses a shorter folder name, so the temporary copy adds the solver tag expected by the analysis scripts.

```bash
set -euo pipefail
work=$(mktemp -d)
rev=1e4e47120123a3834d561584cd667863d2508dfe
git cat-file -e "$rev^{commit}" 2>/dev/null || git fetch origin "$rev"
git archive "$rev" scripts src reports/stage2/inputs | tar -x -C "$work"
export PYTHONPATH="$work/src"

# Only the three named condition directories in the first archive are final.
archives=reports/stage2/small
tar -xzf "$archives/stage2-small.cvc-dev-cpu.tgz" -C "$work" \
  runs/stage2/tool runs/stage2/oracle-loc runs/stage2/bm25
tar -xzf "$archives/stage2-small.cvc-dev-cpu-2.tgz" -C "$work"
runs="$work/runs/stage2"
mkdir "$work/repeat" "$work/complete"
mv "$runs"/codescout/*.30b.* "$work/repeat/"
tar -xzf "$archives/stage2-30b-codescout.cvc-dev-cpu.tgz" -C "$work/complete"
for attempt in "$work"/complete/runs/stage2/codescout/*; do
  name=$(basename "$attempt")
  mv "$attempt" "$runs/codescout/${name%.*}.30b.${name##*.}"
done

timing=reports/stage1/retime-l40s-50
cs=(--retrieval-cost "codescout=$timing/codescout50.l40s.scores.jsonl")
costs=("${cs[@]}" --retrieval-cost "semantic=$timing/semantic50.l40s.scores.jsonl"
       --retrieval-cost "bm25=$timing/bm25.scores.jsonl")
quality=()
for method in bm25 codescout semantic oracle; do
  quality+=(--stage1-scores "$method=$work/reports/stage2/inputs/$method.stage1.scores.jsonl")
done
python3 "$work/scripts/summarize_stage2.py" --runs "$runs" --solver 4b \
  "${costs[@]}" --require-complete > "$work/summary-4b.md"
python3 "$work/scripts/summarize_stage2.py" --runs "$runs" --solver 30b \
  "${cs[@]}" --require-complete > "$work/summary-30b.md"
python3 "$work/scripts/stage2_questions.py" --runs "$runs" \
  "${costs[@]}" "${quality[@]}" --figure "$work/frontier.svg" > "$work/questions.md"
for file in summary-4b.md summary-30b.md questions.md frontier.svg; do
  cmp "reports/stage2/$file" "$work/$file"
done
echo "All four outputs match. Rebuilt files are in $work."
```

Each `cmp` checks the regenerated file byte for byte. To launch new experiments, see [the reproduction guide](../../docs/reproduction.md).

</details>
