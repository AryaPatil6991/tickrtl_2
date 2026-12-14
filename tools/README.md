# TickRTL evaluation kit

Pipeline: **WSL** builds prompts -> **Kaggle GPU** generates Verilog -> **WSL** scores it.
No GPU is needed on your machine. Everything below uses only the Python standard library
on the WSL side.

## 0. One-time self-test in WSL (about 1 minute)
```bash
cd ~/tickrtl
FH=$HOME/FinHardBench/bench; TK=$HOME/tickrtl/bench; VE=$HOME/verilog-eval
python3 tools/make_golden_responses.py --suite finhard=$FH --suite tick=$TK --veval $VE --out golden_responses.jsonl
python3 tools/score.py --responses golden_responses.jsonl --suite finhard=$FH --suite tick=$TK --veval $VE --out golden_scores.csv
```
Expect 100% on FinHardBench and TickRTL, and about 97% on VerilogEval: four VerilogEval
problems cannot pass even with their own reference solution (three hit the benchmark's built-in
timeout, one has a testbench/port mismatch). `--golden-scores` removes those from later summaries.

## 1. Build the prompts (WSL)
```bash
python3 tools/make_prompts.py --suite finhard=$FH --suite tick=$TK --veval $VE --out prompts_all.jsonl
```
The same prompt wrapper (see `tickrtl_common.py`) must be used for the base model, the
fine-tuned model and the training rows.

## 2. Generate on Kaggle
1. kaggle.com -> verify your phone number (Settings) -> create a private Dataset `tickrtl-kit`
   containing `prompts_all.jsonl` and `tools/kaggle_generate.py`.
2. New Notebook -> Add Input -> your dataset. Settings: Accelerator = GPU T4 x2, Internet = On.
3. Cells (smoke test first, then the full run):
```
!pip -q install -U transformers peft accelerate
!python /kaggle/input/tickrtl-kit/kaggle_generate.py --model Qwen/Qwen3.5-4B \
   --prompts /kaggle/input/tickrtl-kit/prompts_all.jsonl \
   --out /kaggle/working/base_qwen4b.jsonl --n 3 --tag base --limit 3
```
Remove `--limit 3` for the full run. The run is resumable: if the session stops, run the
same command again. Download the `.jsonl` from the notebook's Output tab into
`~/tickrtl/` (copy it from your Windows Downloads folder).

For the fine-tuned model, add `--adapter <folder with adapter_config.json> --tag tuned`.
Gated models (Gemma, Llama) need you to accept the license on Hugging Face and add a token.

## 3. Score (WSL)
```bash
python3 tools/score.py --responses base_qwen4b.jsonl --suite finhard=$FH --suite tick=$TK \
   --veval $VE --golden-scores golden_scores.csv --out base_scores.csv --synth --jobs 4
```
Columns in the summary: `sim@1` = pass rate per sample averaged over tasks, `any@n` = tasks with
at least one passing sample, `func@1` and `lat@1` = functional and exact-latency pass rates
(TickRTL tasks), `synth` = Yosys success among designs that pass simulation.

## Notes
- Model-written Verilog is rejected if it contains `$system`, `$fopen` and similar tasks.
- `kaggle_generate.py` could not be tested without a GPU. If model loading fails, send me the error.
