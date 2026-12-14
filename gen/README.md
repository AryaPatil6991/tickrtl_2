# TickRTL data generator

    python3 gen/build_dataset.py --n 1100 --out data --decon <FinHardBench>/bench --decon bench
    python3 gen/reverify_adapted.py --adapted adapted.csv --seed-dir data --out data/adapted_verified.jsonl

Families: pipe_arith, fx_mul, fx_resize, delay_line, field_ops, find_first_set, seq_gap, stream_frame_hdr.
A row is kept only if: golden passes its generated testbench, EVERY mutant (latency+1, latency-1, functional bug,
missing reset, family-specific bugs) fails it, golden synthesizes in Yosys, and shingle overlap with the
decontamination texts is below the threshold.
Outputs: train/val .jsonl/.csv (row_id, prompt, completion), artifacts.jsonl (testbenches), verification_report.csv,
dataset_stats.json. Per-family smoke test: `cd gen && python3 smoke.py fam_misc SeqGap 30`.
