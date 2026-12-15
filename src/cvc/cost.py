"""Stage 2 cost accounting, vLLM /metrics parsing, memory-time, and budget extrapolation."""

from __future__ import annotations

import json
import math
import re
import urllib.request
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Iterable, Mapping, Sequence

# (weights_gib, kv_bytes_per_token) from H4 L40S measurements and decision 0014.
SOLVER_MEM_SPEC: dict[str, tuple[float, int]] = {
    "4b": (7.61, 144 * 1024),
    "30b": (29.10, 96 * 1024),
}

_GIB = 1024**3
_PROM_LINE = re.compile(
    r"^([a-zA-Z_:][a-zA-Z0-9_:]*)(?:\{[^}]*\})?\s+([-+]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][-+]?\d+)?|NaN|[+-]?Inf)$"
)


@dataclass
class RunRecord:
    """Per-task Stage 2 execution record (T13 + decisions 0012, 0016, and 0017)."""

    instance_id: str
    solver: str
    condition: str
    resolved: bool | None
    status: str
    gpu_s: float  # solver GPU-seconds from vLLM request_inference_time_seconds_sum
    wall_s: float
    setup_s: float
    in_tokens: int
    out_tokens: int
    steps: int
    peak_mem_gb: float
    retrieval_gpu_s: float = 0.0
    bundle_tokens: int = 0
    longest_request_tokens: int = 0
    tool_time_s: float = 0.0
    prefill_gpu_s: float = 0.0
    decode_gpu_s: float = 0.0
    queue_s: float = 0.0
    serving_config: dict[str, object] = field(default_factory=dict)

    @property
    def is_infra_failure(self) -> bool:
        """Infrastructure failures (tunnel drop, preemption, counter reset) are rerun, not scored."""
        return self.status == "infra_error"

    @property
    def total_gpu_s(self) -> float:
        return self.gpu_s + self.retrieval_gpu_s

    @property
    def other_time_s(self) -> float:
        """Wall time minus solver GPU and VM tool time (tunnel, network, harness overhead)."""
        return max(0.0, self.wall_s - self.gpu_s - self.tool_time_s)

    @property
    def memory_time_gpu_gb_s(self) -> float:
        return self.peak_mem_gb * self.gpu_s

    @property
    def memory_time_wall_gb_s(self) -> float:
        return self.peak_mem_gb * self.wall_s


@dataclass(frozen=True)
class VllmMetricsSnapshot:
    """Relevant counters and gauges scraped from vLLM's Prometheus `/metrics` endpoint."""

    inference_time_sum: float = 0.0
    inference_time_count: float = 0.0
    prefill_time_sum: float = 0.0
    decode_time_sum: float = 0.0
    queue_time_sum: float = 0.0
    gpu_cache_usage_perc: float = 0.0
    kv_cache_usage_perc: float = 0.0
    # Tokens the server counted over its requests; None when `/metrics` has no such line.
    prompt_tokens_sum: float | None = None
    generation_tokens_sum: float | None = None


def parse_vllm_metrics(text: str) -> VllmMetricsSnapshot:
    """Parse vLLM Prometheus `/metrics` exposition text, summing across label sets."""
    totals: dict[str, float] = {}
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        m = _PROM_LINE.match(line)
        if not m:
            continue
        val = float(m.group(2))
        if math.isfinite(val):
            totals[m.group(1)] = totals.get(m.group(1), 0.0) + val

    if not any(k.startswith("vllm:") for k in totals):
        raise ValueError("no vLLM metrics found in response")

    kv_perc = totals.get("vllm:kv_cache_usage_perc", totals.get("vllm:gpu_cache_usage_perc", 0.0))
    gpu_perc = totals.get("vllm:gpu_cache_usage_perc", kv_perc)
    return VllmMetricsSnapshot(
        inference_time_sum=totals.get("vllm:request_inference_time_seconds_sum", 0.0),
        inference_time_count=totals.get("vllm:request_inference_time_seconds_count", 0.0),
        prefill_time_sum=totals.get("vllm:request_prefill_time_seconds_sum", 0.0),
        decode_time_sum=totals.get("vllm:request_decode_time_seconds_sum", 0.0),
        queue_time_sum=totals.get("vllm:request_queue_time_seconds_sum", 0.0),
        gpu_cache_usage_perc=gpu_perc,
        kv_cache_usage_perc=kv_perc,
        prompt_tokens_sum=totals.get("vllm:request_prompt_tokens_sum"),
        generation_tokens_sum=totals.get("vllm:request_generation_tokens_sum"),
    )


def vllm_metrics_delta(before: VllmMetricsSnapshot, after: VllmMetricsSnapshot) -> dict[str, float | int | None]:
    """Compute per-task vLLM timings between two `/metrics` snapshots at concurrency 1.

    `prompt_tokens` and `generation_tokens` are the server's own token counts for the same requests,
    or None when a snapshot has no such counter. Raises `ValueError` if any cumulative counter
    decreased (indicating a vLLM restart).
    """
    counters = (
        ("gpu_s", before.inference_time_sum, after.inference_time_sum),
        ("requests_f", before.inference_time_count, after.inference_time_count),
        ("prefill_s", before.prefill_time_sum, after.prefill_time_sum),
        ("decode_s", before.decode_time_sum, after.decode_time_sum),
        ("queue_s", before.queue_time_sum, after.queue_time_sum),
    )
    out: dict[str, float | int | None] = {}
    for key, lo, hi in counters:
        if hi + 1e-9 < lo:
            raise ValueError(f"vLLM counter reset detected on {key}: after ({hi}) < before ({lo})")
        delta = max(0.0, hi - lo)
        if key == "requests_f":
            out["requests"] = round(delta)
        else:
            out[key] = delta
    for key, lo, hi in (
        ("prompt_tokens", before.prompt_tokens_sum, after.prompt_tokens_sum),
        ("generation_tokens", before.generation_tokens_sum, after.generation_tokens_sum),
    ):
        if lo is None or hi is None:
            out[key] = None
        elif hi + 1e-9 < lo:
            raise ValueError(f"vLLM counter reset detected on {key}: after ({hi}) < before ({lo})")
        else:
            out[key] = round(hi - lo)
    out["gpu_cache_usage_perc"] = after.gpu_cache_usage_perc
    out["kv_cache_usage_perc"] = after.kv_cache_usage_perc
    return out


def fetch_vllm_metrics(base_url: str, timeout_s: float = 10.0) -> VllmMetricsSnapshot:
    """Fetch and parse `/metrics` from a vLLM base URL (`http://host:port` or `.../v1`)."""
    root = base_url.rstrip("/")
    if root.endswith("/v1"):
        root = root[:-3]
    with urllib.request.urlopen(f"{root}/metrics", timeout=timeout_s) as resp:
        return parse_vllm_metrics(resp.read().decode("utf-8", errors="replace"))


def _parse_iso(ts: str) -> float:
    return datetime.fromisoformat(ts.replace("Z", "+00:00")).timestamp()


def extract_tool_time_s(events: Iterable[Mapping[str, object]]) -> float:
    """Sum elapsed seconds between OpenHands actions and their environment observations."""
    action_ts_by_id: dict[object, float] = {}
    last_action_ts: float | None = None
    total = 0.0
    for ev in events:
        ts_raw = ev.get("timestamp")
        if not isinstance(ts_raw, str):
            continue
        ts = _parse_iso(ts_raw)
        if "action" in ev:
            if "id" in ev:
                action_ts_by_id[ev["id"]] = ts
            last_action_ts = ts
            continue
        if "observation" in ev:
            source = ev.get("source")
            if source is not None and source != "environment":
                continue
            if ev.get("observation") == "agent_state_changed":
                continue
            ref_id = ev.get("action_id") if ev.get("action_id") is not None else ev.get("cause")
            if ref_id is not None:
                start = action_ts_by_id.pop(ref_id, None)
            else:
                start = last_action_ts
            if start is not None and ts >= start:
                total += ts - start
                last_action_ts = None
    return total


def estimate_peak_mem_gb(solver: str, longest_request_tokens: int, overhead_gb: float = 0.0) -> float:
    """Compute peak GPU footprint (GiB) per decision 0012 P0-4 and decision 0016."""
    if solver not in SOLVER_MEM_SPEC:
        raise ValueError(f"unknown solver {solver!r}; expected one of {sorted(SOLVER_MEM_SPEC)}")
    if longest_request_tokens < 0:
        raise ValueError("longest_request_tokens must be >= 0")
    weights_gb, kv_bytes_per_tok = SOLVER_MEM_SPEC[solver]
    return weights_gb + (longest_request_tokens * kv_bytes_per_tok) / _GIB + overhead_gb


def gpu_seconds_per_task(batch_start: float, batch_end: float, n_tasks: int, n_gpus: int = 1) -> float:
    """Legacy batch GPU-seconds helper (used for batched Stage 1 timing, not Stage 2 vLLM)."""
    if n_tasks <= 0 or n_gpus <= 0:
        raise ValueError("n_tasks and n_gpus must be positive")
    if batch_end < batch_start:
        raise ValueError("batch_end must be >= batch_start")
    return (batch_end - batch_start) * n_gpus / n_tasks


def billed_usd(vm_wall_s: float, price_per_h: float) -> float:
    """Billed cloud cost in USD from total VM wall-clock seconds (including setup and idle)."""
    if vm_wall_s < 0 or price_per_h < 0:
        raise ValueError("vm_wall_s and price_per_h must be non-negative")
    return (vm_wall_s / 3600.0) * price_per_h


def wilson_ci(k: int, n: int, z: float = 1.959963984540054) -> tuple[float, float]:
    """Wilson score interval for `k` successes in `n` trials."""
    if n <= 0:
        return (0.0, 0.0)
    p = k / n
    z2 = z * z
    denom = 1.0 + z2 / n
    center = (p + z2 / (2.0 * n)) / denom
    half = (z / denom) * math.sqrt((p * (1.0 - p) + z2 / (4.0 * n)) / n)
    return (max(0.0, center - half), min(1.0, center + half))


def aggregate(records: Sequence[RunRecord]) -> dict[str, object]:
    """Summarize non-infrastructure-error `RunRecord`s with resolve rate, Wilson CI, and costs.

    Failed runs (`crash`, `timeout`, `max_steps`, `resolved=None`) remain in `n_tasks` and
    contribute their GPU and wall time; `infra_error` runs are counted in `infra_reruns` only.
    """
    scored = [r for r in records if not r.is_infra_failure]
    infra_reruns = len(records) - len(scored)
    n_tasks = len(scored)
    n_resolved = sum(1 for r in scored if r.resolved is True)
    resolve_rate = n_resolved / n_tasks if n_tasks else 0.0
    total_gpu_s = sum(r.total_gpu_s for r in scored)
    total_solver_gpu_s = sum(r.gpu_s for r in scored)
    total_wall_s = sum(r.wall_s for r in scored)
    total_tool_s = sum(r.tool_time_s for r in scored)
    total_other_s = sum(r.other_time_s for r in scored)
    total_mem_gpu = sum(r.memory_time_gpu_gb_s for r in scored)
    total_mem_wall = sum(r.memory_time_wall_gb_s for r in scored)

    return {
        "n_tasks": n_tasks,
        "n_resolved": n_resolved,
        "infra_reruns": infra_reruns,
        "resolve_rate": resolve_rate,
        "resolve_rate_ci": wilson_ci(n_resolved, n_tasks),
        "total_gpu_s": total_gpu_s,
        "mean_gpu_s_per_task": total_gpu_s / n_tasks if n_tasks else 0.0,
        "mean_solver_gpu_s_per_task": total_solver_gpu_s / n_tasks if n_tasks else 0.0,
        "gpu_s_per_resolved_task": total_gpu_s / n_resolved if n_resolved else math.inf,
        "mean_wall_s": total_wall_s / n_tasks if n_tasks else 0.0,
        "mean_tool_time_s": total_tool_s / n_tasks if n_tasks else 0.0,
        "mean_other_time_s": total_other_s / n_tasks if n_tasks else 0.0,
        "mean_mem_time_gpu_gb_s": total_mem_gpu / n_tasks if n_tasks else 0.0,
        "mean_mem_time_wall_gb_s": total_mem_wall / n_tasks if n_tasks else 0.0,
        "mem_time_gpu_gb_s_per_resolved_task": total_mem_gpu / n_resolved if n_resolved else math.inf,
        "mem_time_wall_gb_s_per_resolved_task": total_mem_wall / n_resolved if n_resolved else math.inf,
    }


def extrapolate(
    vm_h_per_run: Mapping[str, float],
    n_tasks: int,
    n_conditions: Mapping[str, int],
    price_per_h: float,
) -> tuple[float, float]:
    """Project total billed VM-hours and USD across solvers and conditions."""
    if n_tasks < 0 or price_per_h < 0:
        raise ValueError("n_tasks and price_per_h must be non-negative")
    vm_hours = 0.0
    for solver, count in n_conditions.items():
        if count <= 0:
            continue
        if solver not in vm_h_per_run:
            raise ValueError(f"missing vm_h_per_run entry for solver {solver!r}")
        if vm_h_per_run[solver] < 0:
            raise ValueError(f"vm_h_per_run for {solver!r} must be non-negative")
        vm_hours += vm_h_per_run[solver] * n_tasks * count
    return (vm_hours, vm_hours * price_per_h)


def record_to_json(rec: RunRecord) -> dict:
    return asdict(rec)


def record_from_json(d: dict) -> RunRecord:
    return RunRecord(**d)


def write_records(path: Path, records: Iterable[RunRecord]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w") as f:
        for rec in records:
            f.write(json.dumps(record_to_json(rec)) + "\n")


def load_records(path: Path) -> list[RunRecord]:
    with path.open() as f:
        return [record_from_json(json.loads(line)) for line in f if line.strip()]
