# TickRTL

**A domain-adapted open-weight RTL model trained with explicit cycle-latency contracts for financial FPGA workloads.**
Built for the HackCulture x Adaption *Adaptive Intelligence Challenge*. This is a research artifact; we make no claim that
it is the first model of its kind.

Built by Arya Patil with assistance from Claude (code and drafting); all experiments were run and verified by the author.

| Artifact | Link |
|---|---|
| Dataset (Hugging Face) | https://huggingface.co/datasets/aryapatil6991/tickrtl-latency-contracts |
| Model, LoRA adapter (Hugging Face) | https://huggingface.co/aryapatil6991/TickRTL-Qwen3.5-4B-LoRA |
| Model, merged full weights (Hugging Face) | https://huggingface.co/aryapatil6991/TickRTL-Qwen3.5-4B |
| Dataset (Kaggle) | https://www.kaggle.com/datasets/aryapatil0110/tickrtl-latency-contracts |
| Model (Kaggle, variations `default` = adapter and `merged-fp16` = full weights) | https://www.kaggle.com/models/aryapatil0110/tickrtl-qwen3-5-4b-lora |

## The idea
Low-latency trading RTL is specified by a *cycle contract*: exactly L cycles from accept to output, a single-cycle valid
pulse, initiation interval 1, synchronous active-low reset that drops in-flight data. General code models and benchmarks
mostly check function, not latency. TickRTL generates problems whose testbenches check **both**, then trains on them.
The convention is in [`docs/LATENCY_CONTRACT.md`](docs/LATENCY_CONTRACT.md).

The dataset has **1,062 verified problems** (1,009 train, 53 held-out) across 8 design families.

## What is in this repo
| Path | Purpose |
|---|---|
| `gen/` | Verified problem generators (8 families), cycle-accurate testbench generator, golden + mutant verification, decontamination, re-verification of Adaption-rewritten rows |
| `bench/` | TickRTL-ITCH: 8 test-only tasks (golden RTL, testbench with separate `FUNC` and `LATENCY` verdicts). Layouts are ITCH-*inspired*, **not** protocol compliant |
| `tools/` | Prompt building, Kaggle generation script, scoring (iverilog + yosys), comparison tables with Wilson 95% CIs, adapter key fix |
| `docs/` | Latency-contract convention |
| `assets/` | Adaption Visualize charts and the original-vs-rewritten comparison |

## Pipeline
1. `gen/build_dataset.py` creates problems. Every problem's golden solution must pass its testbench and **every mutant must fail it**.
2. Adaption **Adaptive Data** rewrites the completions. Rewritten rows are re-simulated against the original testbenches
   (`gen/reverify_adapted.py`); only rows that still pass are kept (878 of 1,009).
3. Adaption **AutoScientist** fine-tunes Qwen3.5-4B (LoRA r=32) on the 1,887-row mixed set.
4. Evaluation on Kaggle GPUs (`tools/kaggle_generate.py`), scoring in WSL (`tools/score.py`, `tools/compare.py`).

## Results (1 sample per task, temperature 0.7, max 1536 new tokens)
| Evaluation | Base Qwen3.5-4B | TickRTL v1 |
|---|---|---|
| TickRTL held-out (53, in-distribution) passes | 0 / 53 | **24 / 53 (45.3%, 95% CI 33-59%)** |
| FinHardBench (33, external) passes | 0 / 33 | 1 / 33 |
| VerilogEval spec-to-rtl (152*) passes | 35 (23.0%) | 38 (25.0%), within CI |
| TickRTL-ITCH (8 tasks x 4 samples) passes | 0 / 32 | 0 / 32 |

The merged full-weight model was re-scored on the 53 held-out problems: 83.0% compile, 45.3% pass (24/53), 100% of passing designs synthesize (same as the adapter).

\*4 problems unpassable with their own reference in our environment were excluded.

**Honest reading.** Large gains on in-distribution problems and on compile rate. No demonstrated gain on external pass
rates, and the model does not build large designs such as ITCH decoders. The comparison run on raw (non-adapted) rows was
not compute-matched (AutoScientist stopped it after one iteration), so the improvement cannot be attributed to Adaptive
Data alone. Single samples are noisy.

## Dataset insights (Adaption Visualize and local analysis)
![Design families and required latency](assets/visualize_families_latency.png)
![Completion length by family](assets/visualize_completion_length.png)

- Eight design families, none above about 21% of the 1,887 training prompts.
- **Limitation:** 91% of prompts require 1 to 3 cycles of latency. Pipelines of 5 or more cycles are rare, so the model has seen little of deep-pipeline timing.
- Adaptive Data rewrites (878 verified rows) are longer and documented: median 1,402 vs 835 characters, about 5 comment lines vs 0, and fewer `always` blocks (median 1 vs 2). All still pass the original testbenches. We show they are different, not that they are better. See `assets/adaptive_compare.md`.

![Original vs rewritten length](assets/adaptive_compare.png)

## Reproduce
```bash
python3 gen/smoke.py                       # quick generator check
python3 gen/build_dataset.py --n 1100 --out data
# then follow tools/README.md for the evaluation flow
```
Pass `--decon <dir>` to `build_dataset.py` with the benchmark folders to repeat the overlap check against FinHardBench
and TickRTL-ITCH. `tools/compare_adaptive.py` needs `pip install matplotlib`.
Requires `iverilog` and `yosys`. Adaption steps need your own API key, entered at runtime; **no keys are stored here**.

## License
Apache-2.0 (code, dataset and adapter). Base model Qwen3.5-4B is Apache-2.0.
