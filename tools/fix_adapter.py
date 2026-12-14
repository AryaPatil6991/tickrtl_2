#!/usr/bin/env python3
"""Re-key a LoRA adapter saved from the multimodal Qwen3.5 class so it loads on the text-only class.
Pure Python (no torch): only the safetensors JSON header is rewritten; tensor bytes are copied unchanged.
usage: fix_adapter.py SRC_DIR DST_DIR [--base Qwen/Qwen3.5-4B]"""
import json, os, shutil, struct, sys
src, dst = sys.argv[1], sys.argv[2]
base = sys.argv[sys.argv.index("--base") + 1] if "--base" in sys.argv else "Qwen/Qwen3.5-4B"
os.makedirs(dst, exist_ok=True)
with open(f"{src}/adapter_model.safetensors", "rb") as f:
    n = struct.unpack("<Q", f.read(8))[0]
    header = json.loads(f.read(n))
    data = f.read()
new = {}
for k, v in header.items():
    new[k.replace("model.language_model.", "model.", 1) if k != "__metadata__" else k] = v
new["__metadata__"] = {"format": "pt"}
hb = json.dumps(new, separators=(",", ":")).encode()
hb += b" " * ((8 - len(hb) % 8) % 8)
with open(f"{dst}/adapter_model.safetensors", "wb") as f:
    f.write(struct.pack("<Q", len(hb))); f.write(hb); f.write(data)
cfg = json.load(open(f"{src}/adapter_config.json"))
cfg["exclude_modules"] = None
cfg["base_model_name_or_path"] = base
json.dump(cfg, open(f"{dst}/adapter_config.json", "w"), indent=1)
print("re-keyed", sum(1 for k in header if "language_model" in k), "of", len(header) - ("__metadata__" in header), "tensors ->", dst)
