#!/usr/bin/env python3
"""Generate Verilog for every prompt with a base model, or base + LoRA adapter.
Meant to run in a Kaggle GPU notebook (CPU-only machines are far too slow).

  pip install -q -U transformers peft accelerate
  python kaggle_generate.py --model Qwen/Qwen3.5-9B --prompts prompts_all.jsonl \
      --out base_qwen9b.jsonl --n 3 --tag base
  python kaggle_generate.py --model Qwen/Qwen3.5-9B --adapter ./best-checkpoint \
      --prompts prompts_all.jsonl --out tuned_qwen9b.jsonl --n 3 --tag tuned

Output is JSONL: {task_id, suite, sample, tag, response}. The run can be restarted;
finished (task_id, sample) pairs already in --out are skipped.
Use --limit 3 for a quick smoke test first.
"""
import argparse
import json
import os
import time


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True)
    ap.add_argument("--adapter", default=None, help="LoRA adapter folder (optional)")
    ap.add_argument("--prompts", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--tag", default="run")
    ap.add_argument("--n", type=int, default=3, help="samples per prompt")
    ap.add_argument("--temperature", type=float, default=0.7)
    ap.add_argument("--top_p", type=float, default=1.0)
    ap.add_argument("--max_new_tokens", type=int, default=2048)
    ap.add_argument("--batch", type=int, default=2, help="prompts per batch (each yields n samples)")
    ap.add_argument("--limit", type=int, default=0, help="only the first N prompts (smoke test)")
    ap.add_argument("--suites", default="", help="comma list of suites to run (default all)")
    ap.add_argument("--seed", type=int, default=0)
    a = ap.parse_args()

    import torch
    from transformers import AutoModelForCausalLM, AutoTokenizer

    prompts = [json.loads(l) for l in open(a.prompts) if l.strip()]
    if a.suites:
        keep = set(a.suites.split(","))
        prompts = [p for p in prompts if p["suite"] in keep]
    if a.limit:
        prompts = prompts[: a.limit]

    done = set()
    if os.path.exists(a.out):
        for l in open(a.out):
            if l.strip():
                r = json.loads(l)
                done.add((r["task_id"], r["sample"]))
    todo = [p for p in prompts if any((p["task_id"], j) not in done for j in range(a.n))]
    print(f"{len(prompts)} prompts, {len(todo)} still to do, n={a.n}", flush=True)

    tok = AutoTokenizer.from_pretrained(a.model, padding_side="left")
    if tok.pad_token is None:
        tok.pad_token = tok.eos_token
    model = AutoModelForCausalLM.from_pretrained(a.model, torch_dtype=torch.float16, device_map="auto")
    if a.adapter:
        from peft import PeftModel
        model = PeftModel.from_pretrained(model, a.adapter)
    model.eval()
    torch.manual_seed(a.seed)

    def render(prompt):
        msgs = [{"role": "user", "content": prompt}]
        try:  # thinking-capable models: ask for no thinking block
            return tok.apply_chat_template(msgs, tokenize=False, add_generation_prompt=True,
                                           enable_thinking=False)
        except TypeError:
            return tok.apply_chat_template(msgs, tokenize=False, add_generation_prompt=True)

    t0 = time.time()
    with open(a.out, "a") as out:
        for i in range(0, len(todo), a.batch):
            chunk = todo[i : i + a.batch]
            texts = [render(p["prompt"]) for p in chunk]
            enc = tok(texts, return_tensors="pt", padding=True, add_special_tokens=False).to(model.device)
            with torch.no_grad():
                gen = model.generate(
                    **enc, do_sample=True, temperature=a.temperature, top_p=a.top_p,
                    max_new_tokens=a.max_new_tokens, num_return_sequences=a.n,
                    pad_token_id=tok.pad_token_id)
            new = gen[:, enc["input_ids"].shape[1]:]
            decoded = tok.batch_decode(new, skip_special_tokens=True)
            for pi, p in enumerate(chunk):
                for j in range(a.n):
                    if (p["task_id"], j) in done:
                        continue
                    out.write(json.dumps({"task_id": p["task_id"], "suite": p["suite"], "sample": j,
                                          "tag": a.tag, "response": decoded[pi * a.n + j]}) + "\n")
            out.flush()
            el = time.time() - t0
            print(f"{min(i + a.batch, len(todo))}/{len(todo)} prompts done, {el/60:.1f} min", flush=True)


if __name__ == "__main__":
    main()
