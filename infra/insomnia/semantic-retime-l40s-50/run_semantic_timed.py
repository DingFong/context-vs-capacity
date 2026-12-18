"""Wrapper: time model loading once, warm up, then run the repo runner unchanged on the pool."""
import json, sys, time
import torch
import cvc.methods.semantic as s
from cvc.methods._cli import run_method

out = sys.argv[sys.argv.index("--out") + 1]
t = time.perf_counter()
model = s._get_model()
load_s = time.perf_counter() - t
s._encode(model, ["def f(x):\n    return x + 1"] * 8)          # warm-up, not part of any task
s._encode(model, ["class A:\n    def g(self, y):\n        return [i * y for i in range(10)]"] * 32)
meta = {"model": s._MODEL_NAME, "device": str(model.device), "max_seq_length": model.max_seq_length,
        "model_load_s": round(load_s, 3), "torch": torch.__version__, "cuda_build": torch.version.cuda,
        "gpu": torch.cuda.get_device_name(0) if torch.cuda.is_available() else None}
print("META", json.dumps(meta), flush=True)
assert str(model.device).startswith("cuda"), "model is NOT on the GPU; refusing to produce timings"
open(out.replace(".ranked.jsonl", ".meta.json"), "w").write(json.dumps(meta, indent=1))
run_method(s.retrieve)
