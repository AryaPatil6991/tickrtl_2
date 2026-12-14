#!/usr/bin/env python3
"""Generate TickRTL-ITCH tasks 2-8 (ITCH-inspired message decoders + a BBO updater).
Each task: design_description.txt, golden.v, testbench.v (FUNC / LATENCY verdicts), mutants/*.v.
Layouts are ITCH-inspired and NOT claimed to be protocol compliant."""
import argparse, os, random, subprocess, sys, tempfile, shutil
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import pipe_tail

HDR = [("stock_locate", 1, 2), ("tracking_num", 3, 2), ("timestamp", 5, 6)]
KNOWN = {"A": 36, "X": 23, "D": 19, "U": 35, "E": 31}
TASKS = {
    "ITCH_ADD": dict(mod="itch_add_dec", t="A", name="Add Order", L=1, fields=[
        ("order_ref", 11, 8, "be"), ("is_buy", 19, 1, "buy"), ("shares", 20, 4, "be"), ("stock", 24, 8, "be"), ("price", 32, 4, "be")]),
    "ITCH_CANCEL": dict(mod="itch_cancel_dec", t="X", name="Order Cancel", L=1, fields=[
        ("order_ref", 11, 8, "be"), ("cancel_shares", 19, 4, "be")]),
    "ITCH_DELETE": dict(mod="itch_delete_dec", t="D", name="Order Delete", L=1, fields=[("order_ref", 11, 8, "be")]),
    "ITCH_REPLACE": dict(mod="itch_replace_dec", t="U", name="Order Replace", L=1, fields=[
        ("orig_ref", 11, 8, "be"), ("new_ref", 19, 8, "be"), ("shares", 27, 4, "be"), ("price", 31, 4, "be")]),
    "ITCH_EXEC": dict(mod="itch_exec_dec", t="E", name="Order Executed", L=1, fields=[
        ("order_ref", 11, 8, "be"), ("exec_shares", 19, 4, "be"), ("match_num", 23, 8, "be")]),
}
WID = lambda f: 1 if f[3] == "buy" else 8 * f[2]


def bytes_of(task, k):
    return f"b{k}"


# ------------------------------------------------------------------ RTL emission (decoders)
def emit_dec(task, L=None, bug=None):
    d = TASKS[task]
    T, LEN, fields = ord(d["t"]), KNOWN[d["t"]], d["fields"]
    L = (L or d["L"])
    last = LEN - 1 if bug != "len" else LEN - 2
    tcond = "1'b1" if bug == "type" else f"(in_data == 8'h{T:02x})"
    out = [f"module {d['mod']} (", "    input clk,", "    input rst_n,", "    input in_valid,", "    input in_sop,",
           "    input [7:0] in_data,", "    output msg_valid,"]
    ports = [(n, 8 * nb, ) for n, o, nb in HDR]
    allf = [(n, 8 * nb) for n, o, nb in HDR] + [(f[0], WID(f)) for f in fields]
    for i, (n, w) in enumerate(allf):
        out.append(f"    output {'' if w == 1 else f'[{w-1}:0] '}{n}" + ("," if i < len(allf) - 1 else ""))
    out.append(");")
    out += ["  reg [5:0] idx;", "  reg active;"]
    for k in range(LEN - 1):
        out.append(f"  reg [7:0] b{k}_r;")
    for k in range(1, LEN - 1):
        out.append(f"  wire [7:0] b{k} = (idx == {k}) ? in_data : b{k}_r;")
    out.append(f"  wire [7:0] b{LEN-1} = in_data;")
    out.append("  wire [7:0] b0 = b0_r;")
    out.append(f"  wire acc = in_valid && !in_sop && active && (idx == {last});")
    rs = "" if bug != "noreset" else None
    out.append("  always @(posedge clk) begin")
    if bug == "noreset":
        out.append("    if (1'b0) begin end")
    else:
        out.append("    if (!rst_n) begin idx <= 6'd0; active <= 1'b0; end")
    out += ["    else if (in_valid) begin",
            f"      if (in_sop) begin idx <= 6'd1; active <= {tcond}; end",
            "      else if (active) begin",
            f"        if (idx == {last}) begin active <= 1'b0; idx <= 6'd0; end else idx <= idx + 6'd1;",
            "      end", "    end", "  end"]
    out.append("  always @(posedge clk) begin")
    out.append("    if (in_valid && in_sop) b0_r <= in_data;")
    for k in range(1, LEN - 1):
        out.append(f"    if (in_valid && !in_sop && active && idx == {k}) b{k}_r <= in_data;")
    out.append("  end")

    def be(off, nb, swap=False):
        bs = [f"b{off+j}" for j in range(nb)]
        if swap:
            bs = bs[::-1]
        return "{" + ", ".join(bs) + "}"
    st = []
    for n, o, nb in HDR:
        st.append((n, 8 * nb, be(o, nb)))
    for i, f in enumerate(fields):
        n, o, nb, kind = f
        if kind == "buy":
            st.append((n, 1, f"(b{o} == 8'h42)"))
        else:
            st.append((n, 8 * nb, be(o, nb, swap=(bug == "func" and i == 0))))
    out += pipe_tail(L, "acc", st, "msg_valid", [(n, n) for n, _, _ in st], noreset=(bug == "noreset"))
    out.append("endmodule")
    return "\n".join(out) + "\n"


def emit_dispatch(L=2, bug=None):
    LEN = 36
    out = ["module itch_dispatch (", "    input clk,", "    input rst_n,", "    input in_valid,", "    input in_sop,",
           "    input [7:0] in_data,", "    output msg_valid,", "    output [7:0] msg_type,", "    output [63:0] order_ref,",
           "    output [31:0] shares,", "    output [31:0] price", ");",
           "  reg [5:0] idx;", "  reg active;"]
    for k in range(LEN - 1):
        out.append(f"  reg [7:0] b{k}_r;")
    for k in range(1, LEN - 1):
        out.append(f"  wire [7:0] b{k} = (idx == {k}) ? in_data : b{k}_r;")
    out.append(f"  wire [7:0] b{LEN-1} = in_data;")
    out.append("  wire [7:0] b0 = b0_r;")
    lens = {"A": 35, "X": 22, "D": 18, "U": 34, "E": 30}
    if bug == "len":
        lens["U"] = 33
    out.append("  wire [5:0] lastidx = (b0_r == 8'h41) ? 6'd%d : (b0_r == 8'h58) ? 6'd%d : (b0_r == 8'h44) ? 6'd%d : (b0_r == 8'h55) ? 6'd%d : 6'd%d;"
               % (lens["A"], lens["X"], lens["D"], lens["U"], lens["E"]))
    known = "(in_data == 8'h41) || (in_data == 8'h58) || (in_data == 8'h44) || (in_data == 8'h55) || (in_data == 8'h45)"
    if bug == "type":
        known = "(in_data == 8'h41) || (in_data == 8'h58) || (in_data == 8'h44) || (in_data == 8'h55)"
    out.append("  wire acc = in_valid && !in_sop && active && (idx == lastidx);")
    out.append("  always @(posedge clk) begin")
    if bug == "noreset":
        out.append("    if (1'b0) begin end")
    else:
        out.append("    if (!rst_n) begin idx <= 6'd0; active <= 1'b0; end")
    out += ["    else if (in_valid) begin",
            f"      if (in_sop) begin idx <= 6'd1; active <= {known}; end",
            "      else if (active) begin",
            "        if (idx == lastidx) begin active <= 1'b0; idx <= 6'd0; end else idx <= idx + 6'd1;",
            "      end", "    end", "  end", "  always @(posedge clk) begin",
            "    if (in_valid && in_sop) b0_r <= in_data;"]
    for k in range(1, LEN - 1):
        out.append(f"    if (in_valid && !in_sop && active && idx == {k}) b{k}_r <= in_data;")
    out.append("  end")
    ref = "{b11, b12, b13, b14, b15, b16, b17, b18}"
    if bug == "func":
        ref = "{b18, b17, b16, b15, b14, b13, b12, b11}"
    sh = "((b0 == 8'h41) ? {b20, b21, b22, b23} : (b0 == 8'h55) ? {b27, b28, b29, b30} : (b0 == 8'h44) ? 32'd0 : {b19, b20, b21, b22})"
    pr = "((b0 == 8'h41) ? {b32, b33, b34, b35} : (b0 == 8'h55) ? {b31, b32, b33, b34} : 32'd0)"
    st = [("t", 8, "b0"), ("r", 64, ref), ("s", 32, sh), ("p", 32, pr)]
    out += pipe_tail(L, "acc", st, "msg_valid", [("msg_type", "t"), ("order_ref", "r"), ("shares", "s"), ("price", "p")],
                     noreset=(bug == "noreset"))
    out.append("endmodule")
    return "\n".join(out) + "\n"


def emit_bbo(L=1, bug=None):
    out = ["module itch_bbo (", "    input clk,", "    input rst_n,", "    input ev_valid,", "    input ev_is_buy,",
           "    input [31:0] ev_price,", "    output bbo_valid,", "    output bid_vld,", "    output [31:0] bid_px,",
           "    output ask_vld,", "    output [31:0] ask_px", ");",
           "  reg bv, av;", "  reg [31:0] bp, ap;"]
    better_b = "(ev_price < bp)" if bug == "minmax" else "(ev_price > bp)"
    if bug == "ask_init":
        better_a = "(ev_price < ap)"
        a_cond = f"(ev_is_buy ? ap : (({better_a}) ? ev_price : ap))"
        out.append(f"  wire [31:0] nap = {a_cond};")
    else:
        out.append("  wire [31:0] nap = ev_is_buy ? ap : ((!av || ev_price < ap) ? ev_price : ap);")
    out.append(f"  wire [31:0] nbp = ev_is_buy ? ((!bv || {better_b}) ? ev_price : bp) : bp;")
    out.append("  wire nbv = bv | ev_is_buy;")
    out.append("  wire nav = av | ~ev_is_buy;")
    out.append("  always @(posedge clk) begin")
    if bug == "noreset":
        out.append("    if (1'b0) begin end")
    else:
        out.append("    if (!rst_n) begin bv <= 1'b0; av <= 1'b0; bp <= 32'd0; ap <= 32'd0; end")
    out += ["    else if (ev_valid) begin bv <= nbv; av <= nav; bp <= nbp; ap <= nap; end", "  end"]
    if bug == "noreset":
        out.insert(out.index("  always @(posedge clk) begin"), "  initial begin bv = 0; av = 0; bp = 0; ap = 0; end")
    st = [("bv_o", 1, "nbv"), ("av_o", 1, "nav"), ("bp_o", 32, "nbp"), ("ap_o", 32, "nap")]
    out += pipe_tail(L, "ev_valid", st, "bbo_valid", [("bid_vld", "bv_o"), ("ask_vld", "av_o"), ("bid_px", "bp_o"), ("ask_px", "ap_o")],
                     noreset=(bug == "noreset"))
    out.append("endmodule")
    return "\n".join(out) + "\n"


# ------------------------------------------------------------------ stimulus + reference models
def hdr_bytes(rng, t):
    return [t, rng.getrandbits(8), rng.getrandbits(8), rng.getrandbits(8), rng.getrandbits(8)] + [rng.getrandbits(8) for _ in range(6)]


def make_msg(rng, t, length):
    return hdr_bytes(rng, ord(t) if isinstance(t, str) else t) + [rng.getrandbits(8) for _ in range(length - 11)]


def fields_of(msg, task_fields):
    out = []
    return out


def stream_stim(rng, pool_fn, LEN_of, model_fn, L, nmsg=70):
    """Build per-cycle stimulus: list of dicts rst_n,in_valid,in_sop,in_data; returns stim, events[(obs_idx, packed values)]."""
    stim = [dict(rst_n=0, in_valid=rng.getrandbits(1), in_sop=rng.getrandbits(1), in_data=rng.getrandbits(8)) for _ in range(2)]
    resets_at = set()
    for mi in range(nmsg):
        for _ in range(rng.choice([0, 0, 0, 1, 2, 3])):
            stim.append(dict(rst_n=1, in_valid=0, in_sop=0, in_data=rng.getrandbits(8)))
        msg = pool_fn(rng)
        cut = rng.randrange(1, len(msg)) if rng.random() < 0.08 else None
        for i, b in enumerate(msg):
            rst = 0 if cut == i else 1
            stim.append(dict(rst_n=rst, in_valid=1, in_sop=int(i == 0), in_data=b, _msg=msg if i == len(msg) - 1 else None))
    for _ in range(L + 6):
        stim.append(dict(rst_n=1, in_valid=0, in_sop=0, in_data=0))
    events = model_fn(stim, L)
    return stim, events


def run_parser_model(task_len_fn, fields_fn):
    def model(stim, L):
        active = False; buf = []; events = []
        for t, s in enumerate(stim):
            if not s["rst_n"]:
                active = False; buf = []
                continue
            if s["in_valid"]:
                if s["in_sop"]:
                    buf = [s["in_data"]]
                    active = task_len_fn(s["in_data"]) is not None
                elif active:
                    buf.append(s["in_data"])
                    if len(buf) == task_len_fn(buf[0]):
                        events.append((t, fields_fn(buf)))
                        active = False
        res = []
        for t, v in events:
            if any(t + k < len(stim) and not stim[t + k]["rst_n"] for k in range(1, L)):
                continue
            res.append((t + L - 1, v))
        return res
    return model


def be_int(buf, off, nb):
    v = 0
    for j in range(nb):
        v = (v << 8) | buf[off + j]
    return v


def other_types(avoid):
    return [c for c in "SRHPQYBFC" if c != avoid]


# ------------------------------------------------------------------ testbench text
def make_tb(mod, in_ports, out_ports, stim, events, L):
    """in_ports: [(name,w)] excluding rst_n; out_ports: [(name,w)] excluding valid name 'VALID'; events: [(obs_idx, packed)]"""
    n = len(stim)
    ib = 1 + sum(w for _, w in in_ports)
    ob = sum(w for _, w in out_ports)
    expv = [0] * n
    for t, _ in events:
        expv[t] = 1
    o = ["`timescale 1ns/1ps", f"// Self-checking testbench for {mod}. Verdict lines: FUNC PASS/FAIL, LATENCY PASS/FAIL, ALL TESTS PASSED.",
         "// FUNC tolerates pulses up to TOL cycles late; LATENCY requires the exact cycle.", "module tb;",
         f"  parameter EXPECT_L = {L};", "  parameter TOL = 4;", f"  localparam N = {n};", f"  localparam NEV = {len(events)};",
         f"  localparam IB = {ib};", f"  localparam OB = {ob};", "  reg clk = 0;", "  reg rst_n;"]
    for nm, w in in_ports:
        o.append(f"  reg {'' if w == 1 else f'[{w-1}:0] '}{nm};")
    o.append("  wire msg_valid_w;") if False else None
    vname = VALID_NAME[mod]
    o.append(f"  wire {vname};")
    for nm, w in out_ports:
        o.append(f"  wire {'' if w == 1 else f'[{w-1}:0] '}{nm};")
    conns = [".clk(clk)", ".rst_n(rst_n)"] + [f".{nm}({nm})" for nm, _ in in_ports] + [f".{vname}({vname})"] + [f".{nm}({nm})" for nm, _ in out_ports]
    o.append(f"  {mod} dut ({', '.join(conns)});")
    o += ["  always #5 clk = ~clk;", "  reg [IB-1:0] stim_mem [0:N-1];", "  reg expv_mem [0:N-1];",
          "  integer ev_idx [0:NEV-1];", "  reg [OB-1:0] ev_dat [0:NEV-1];",
          "  wire [OB-1:0] outs = {" + ", ".join(nm for nm, _ in out_ports) + "};",
          "  integer t, n_seen, lag, func_fail, lat_fail, pr;", "  initial begin"]
    for t, s in enumerate(stim):
        v = s["rst_n"] & 1
        for nm, w in in_ports:
            v = (v << w) | (s[nm] & ((1 << w) - 1))
        o.append(f"    stim_mem[{t}] = {ib}'h{v:x}; expv_mem[{t}] = 1'b{expv[t]};")
    for i, (t, val) in enumerate(events):
        o.append(f"    ev_idx[{i}] = {t}; ev_dat[{i}] = {ob}'h{val:x};")
    o += ["    n_seen = 0; func_fail = 0; lat_fail = 0; pr = 0;",
          "    {rst_n, " + ", ".join(nm for nm, _ in in_ports) + "} = stim_mem[0];",
          "    for (t = 0; t < N; t = t + 1) begin", "      @(posedge clk); #1;",
          "      if (t + 1 < N) {rst_n, " + ", ".join(nm for nm, _ in in_ports) + "} = stim_mem[t+1];", "      #1;",
          f"      if ({vname} !== expv_mem[t]) begin lat_fail = 1; if (pr < 5) begin pr = pr + 1; $display(\"LAT cycle %0d: valid=%b expected %b\", t, {vname}, expv_mem[t]); end end",
          f"      if ({vname} === 1'b1) begin", "        if (n_seen >= NEV) func_fail = 1;", "        else begin",
          "          lag = t - ev_idx[n_seen];", "          if (lag < 0 || lag > TOL) func_fail = 1;",
          "          if (outs !== ev_dat[n_seen]) begin func_fail = 1; if (pr < 5) begin pr = pr + 1; $display(\"FAIL event %0d: got %h exp %h\", n_seen, outs, ev_dat[n_seen]); end end",
          "          n_seen = n_seen + 1;", "        end",
          f"      end else if ({vname} !== 1'b0) begin func_fail = 1; lat_fail = 1; end", "    end",
          "    if (n_seen != NEV) begin func_fail = 1; $display(\"FAIL: %0d events seen, expected %0d\", n_seen, NEV); end",
          "    if (func_fail) $display(\"FUNC FAIL\"); else $display(\"FUNC PASS\");",
          "    if (lat_fail) $display(\"LATENCY FAIL\"); else $display(\"LATENCY PASS\");",
          "    if (!func_fail && !lat_fail) $display(\"ALL TESTS PASSED\");", "    $finish;", "  end",
          "  initial begin #(N*10*3 + 2000); $display(\"TIMEOUT\"); $finish; end", "endmodule"]
    return "\n".join(o) + "\n"


VALID_NAME = {}


def pack(vals):
    v = 0
    for w, x in vals:
        v = (v << w) | (x & ((1 << w) - 1))
    return v


# ------------------------------------------------------------------ task assembly
def build_decoder(task, rng):
    d = TASKS[task]; mod = d["mod"]; VALID_NAME[mod] = "msg_valid"
    LEN = KNOWN[d["t"]]
    fields = d["fields"]
    allw = [(n, 8 * nb) for n, o, nb in HDR] + [(f[0], WID(f)) for f in fields]

    def pool(rng):
        r = rng.random()
        if r < 0.5:
            m = make_msg(rng, d["t"], LEN)
            if d["t"] == "A":
                m[19] = rng.choice([0x42, 0x53])
            return m
        if r < 0.75:
            t = rng.choice([c for c in KNOWN if c != d["t"]])
            return make_msg(rng, t, KNOWN[t])
        t = rng.choice(other_types(d["t"]))
        return make_msg(rng, t, rng.randint(11, 40))

    def fields_fn(buf):
        vals = [(8 * nb, be_int(buf, o, nb)) for n, o, nb in HDR]
        for n, o, nb, kind in fields:
            vals.append((1, int(buf[o] == 0x42)) if kind == "buy" else (8 * nb, be_int(buf, o, nb)))
        return pack(vals)
    model = run_parser_model(lambda t: LEN if t == ord(d["t"]) else None, fields_fn)
    stim, ev = stream_stim(rng, pool, None, model, d["L"], 90)
    ev = [(t, v) for t, v in ev]
    return mod, stim, ev, allw


def build_dispatch(rng):
    mod = "itch_dispatch"; VALID_NAME[mod] = "msg_valid"
    ow = [("msg_type", 8), ("order_ref", 64), ("shares", 32), ("price", 32)]

    def pool(rng):
        if rng.random() < 0.72:
            t = rng.choice(list(KNOWN))
            return make_msg(rng, t, KNOWN[t])
        return make_msg(rng, rng.choice("SRHPQYBFC"), rng.randint(11, 40))

    def fields_fn(b):
        t = chr(b[0])
        sh = {"A": 20, "X": 19, "E": 19, "U": 27}.get(t)
        shares = be_int(b, sh, 4) if sh else 0
        price = be_int(b, 32, 4) if t == "A" else (be_int(b, 31, 4) if t == "U" else 0)
        return pack([(8, b[0]), (64, be_int(b, 11, 8)), (32, shares), (32, price)])
    model = run_parser_model(lambda t: KNOWN.get(chr(t)), fields_fn)
    stim, ev = stream_stim(rng, pool, None, model, 2, 110)
    return mod, stim, ev, ow


def build_bbo(rng):
    mod = "itch_bbo"; VALID_NAME[mod] = "bbo_valid"
    T = 320
    stim = [dict(rst_n=0, ev_valid=rng.getrandbits(1), ev_is_buy=rng.getrandbits(1), ev_price=rng.getrandbits(32)) for _ in range(2)]
    events = []
    bv = av = False; bp = ap = 0
    t = 2
    resets = {rng.randrange(40, T - 20) for _ in range(3)}
    while len(stim) < T:
        t = len(stim)
        rst = 0 if t in resets else 1
        v = int(rng.random() < 0.7) if t > 6 else 1
        price = rng.choice([rng.randrange(90, 130), rng.randrange(80, 140), rng.getrandbits(32), rng.randrange(1, 6), 0xFFFFFFFF])
        stim.append(dict(rst_n=rst, ev_valid=v, ev_is_buy=rng.getrandbits(1), ev_price=price))
    for _ in range(8):
        stim.append(dict(rst_n=1, ev_valid=0, ev_is_buy=0, ev_price=0))
    out = []
    for t, s in enumerate(stim):
        if not s["rst_n"]:
            bv = av = False; bp = ap = 0
            continue
        if s["ev_valid"]:
            p = s["ev_price"]
            if s["ev_is_buy"]:
                bp = p if (not bv or p > bp) else bp; bv = True
            else:
                ap = p if (not av or p < ap) else ap; av = True
            out.append((t, pack([(1, int(bv)), (1, int(av)), (32, bp), (32, ap)])))
    ow = [("bid_vld", 1), ("ask_vld", 1), ("bid_px", 32), ("ask_px", 32)]
    # output order in the TB's concatenation: bid_vld, ask_vld, bid_px, ask_px
    return mod, stim, out, ow


# ------------------------------------------------------------------ descriptions
COMMON_TIMING = """Timing contract:
  - Inputs are sampled at the rising edge of clk. The "accept edge" of a byte is the
    rising edge at which the design samples it.
  - Latency L counts rising edges, with the accept edge as edge 1. L = 1 means the output
    comes from a register and is visible right after the accept edge, L = 2 means one more
    register stage, and so on. The latency must be exact. Earlier or later is wrong.
  - Triggering event: the last byte of the message, sampled at its accept edge.
  - Latency L = {L}: msg_valid is high, and all fields are correct, {when}.
  - msg_valid is a single-cycle pulse, exactly one pulse per matching message.
  - Initiation interval II = 1: a message may start on the cycle right after the last byte of
    the previous one, and each matching message must produce its own pulse at the same latency.
  - Reset (rst_n = 0, synchronous): msg_valid is 0 and any partially received message is
    discarded; later bytes of that message (in_sop = 0) are ignored. Results still in the
    pipeline when reset is sampled are dropped. No input is accepted while rst_n = 0.
  - Output fields only need to be correct in the cycle where msg_valid = 1."""

STREAM_RULES = """  - A message starts when in_valid = 1 and in_sop = 1. That byte is message byte 0 (the type byte).
  - The remaining bytes of the message arrive on the next consecutive cycles with in_valid = 1 and
    in_sop = 0 (no gaps inside a message). Idle cycles (in_valid = 0) may occur between messages;
    in_data is arbitrary on idle cycles and must be ignored.
  - A new message may start on the cycle right after the last byte of the previous message.
  - Bytes with in_valid = 1 and in_sop = 0 that arrive when no message is in progress (for example
    right after reset, or in the middle of a message that is not of interest) are ignored.
  - Not tested: in_sop = 1 in the middle of a message; in_sop = 1 with in_valid = 0."""

HDR_TEXT = """      byte 0       message type (ASCII character)
      bytes 1-2    stock_locate (big-endian)
      bytes 3-4    tracking_num (big-endian)
      bytes 5-10   timestamp, 48 bits (big-endian)"""


def description(task):
    if task == "ITCH_BBO":
        return """Design a best-bid-and-offer (BBO) tracker for a stream of buy and sell order events. The
event format is a simplified, documented model inspired by order-book feeds and is not
claimed to be protocol compliant.

Module name: itch_bbo

Ports:
  - input  clk, rst_n
  - input         ev_valid       // an order event is presented this cycle
  - input         ev_is_buy      // 1 = buy order, 0 = sell order
  - input  [31:0] ev_price       // unsigned price
  - output        bbo_valid      // the four outputs below are valid
  - output        bid_vld        // at least one buy event has been seen since reset
  - output [31:0] bid_px         // best (highest) buy price, 0 while bid_vld = 0
  - output        ask_vld        // at least one sell event has been seen since reset
  - output [31:0] ask_px         // best (lowest) sell price, 0 while ask_vld = 0

Functional specification:
  - Every accepted event (ev_valid = 1) is an order that is added to the book. Orders are never removed.
  - The best bid is the highest price among all accepted buy events since reset; the best ask is the
    lowest price among all accepted sell events since reset. Equal prices change nothing.
  - After each accepted event, bid_vld, bid_px, ask_vld and ask_px describe the book including that event.
  - A buy event does not change the ask side and a sell event does not change the bid side.
  - Cycles with ev_valid = 0 do not change the book.

Timing contract:
  - Inputs are sampled at the rising edge of clk (the accept edge, edge 1).
  - Latency L = 1: bbo_valid is high, and the four outputs are correct, immediately after the accept edge
    (one register stage). The latency must be exact. Earlier or later is wrong.
  - bbo_valid is high for exactly one cycle per accepted event; events may arrive on consecutive cycles
    (II = 1), giving consecutive valid cycles.
  - Reset (rst_n = 0, synchronous): bbo_valid is 0 and the book is emptied (both sides invalid, prices 0).
    No input is accepted while rst_n = 0.
  - The outputs only need to be correct in the cycle where bbo_valid = 1.
"""
    if task == "ITCH_DISPATCH":
        return f"""Design a streaming message dispatcher for an ITCH-inspired market data feed. The message layouts
are simplified models inspired by order-book feeds and are not claimed to be protocol compliant.

Module name: itch_dispatch

Ports:
  - input  clk, rst_n
  - input        in_valid        // in_data carries a byte this cycle
  - input        in_sop          // this byte is the first byte of a message (only with in_valid)
  - input  [7:0] in_data         // one message byte per cycle
  - output       msg_valid       // the fields below are valid
  - output [7:0]  msg_type       // message byte 0
  - output [63:0] order_ref      // order reference (see below)
  - output [31:0] shares         // share count (see below)
  - output [31:0] price          // price (see below)

Functional specification:
  - Message framing:
{STREAM_RULES}
  - Message types and exact lengths in bytes (byte 0 is the type character, all multi-byte fields are
    big-endian, most significant byte first):
      'A' (0x41) Add:      11 header bytes, order_ref bytes 11-18, side byte 19, shares bytes 20-23,
                           stock bytes 24-31, price bytes 32-35       (36 bytes)
      'X' (0x58) Cancel:   11 header bytes, order_ref bytes 11-18, cancelled shares bytes 19-22  (23 bytes)
      'D' (0x44) Delete:   11 header bytes, order_ref bytes 11-18                                (19 bytes)
      'U' (0x55) Replace:  11 header bytes, original order_ref bytes 11-18, new order_ref bytes 19-26,
                           shares bytes 27-30, price bytes 31-34                                 (35 bytes)
      'E' (0x45) Executed: 11 header bytes, order_ref bytes 11-18, executed shares bytes 19-22,
                           match number bytes 23-30                                              (31 bytes)
    The 11 header bytes are: type (byte 0), stock_locate (bytes 1-2), tracking_num (bytes 3-4),
    timestamp (bytes 5-10).
  - A message of one of these five types always has exactly the length given above. Messages of any other
    type character have an arbitrary length of at least 11 bytes and must be ignored completely (no pulse).
  - For each of the five types, on the last byte of the message, the outputs are:
      msg_type  = byte 0
      order_ref = order_ref (for 'U': the original order_ref, bytes 11-18)
      shares    = 'A': shares; 'X': cancelled shares; 'E': executed shares; 'U': shares; 'D': 0
      price     = 'A': price; 'U': price; all other types: 0

{COMMON_TIMING.format(L=2, when="after rising edge number 2, counting the accept edge of the last message byte as edge 1 (two register stages in total)")}
"""
    d = TASKS[task]
    LEN = KNOWN[d["t"]]
    pl = ["  - input  clk, rst_n", "  - input        in_valid          // in_data carries a byte this cycle",
          "  - input        in_sop            // this byte is the first byte of a message (only with in_valid)",
          "  - input  [7:0] in_data           // one message byte per cycle",
          "  - output       msg_valid         // the fields below are valid",
          "  - output [15:0] stock_locate     // header bytes 1-2, big-endian",
          "  - output [15:0] tracking_num     // header bytes 3-4, big-endian",
          "  - output [47:0] timestamp        // header bytes 5-10, big-endian"]
    lay = [f"      bytes 0-10   header: type {repr(d['t'])} (0x{ord(d['t']):02x}), stock_locate, tracking_num, timestamp (as above)"]
    for n, o, nb, kind in d["fields"]:
        if kind == "buy":
            pl.append(f"  - output        is_buy           // 1 if message byte {o} is the ASCII character 'B', 0 if it is 'S'")
            lay.append(f"      byte  {o}      side: ASCII 'B' (0x42) = buy, 'S' (0x53) = sell")
        else:
            pl.append(f"  - output [{8*nb-1}:0] {n:<14s}// message bytes {o}-{o+nb-1}, big-endian")
            lay.append(f"      bytes {o}-{o+nb-1}".ljust(19) + f"{n}")
    when = "immediately after the accept edge of the last message byte (one register stage)"
    return f"""Design a streaming decoder for an ITCH-inspired {d['name']} message. The layout is a simplified,
documented model inspired by order-book feeds and is not claimed to be protocol compliant.

Module name: {d['mod']}

Ports:
""" + "\n".join(pl) + f"""

Functional specification:
  - Message framing:
{STREAM_RULES}
  - Only messages whose type byte (byte 0) is the ASCII character '{d['t']}' (0x{ord(d['t']):02x}) are of interest.
    Such a message always has exactly {LEN} bytes. Messages of any other type, of any length of at least 11
    bytes, must be ignored completely (no pulse), including messages of the other order-book types.
  - Layout of a '{d['t']}' message, all multi-byte fields big-endian (most significant byte first):
{HDR_TEXT}
""" + "\n".join(lay[1:]) + f"""
  - On the last byte (byte {LEN-1}) of a '{d['t']}' message, msg_valid pulses and all output fields carry the
    values of that message.

{COMMON_TIMING.format(L=1, when=when)}
"""


# ------------------------------------------------------------------ verification
def run(module_v, tb_v):
    d = tempfile.mkdtemp()
    try:
        open(f"{d}/m.v", "w").write(module_v); open(f"{d}/tb.v", "w").write(tb_v)
        c = subprocess.run(["iverilog", "-g2012", "-o", f"{d}/a", f"{d}/tb.v", f"{d}/m.v"], capture_output=True, text=True)
        if c.returncode:
            return "COMPILE ERROR " + c.stderr[:400]
        return subprocess.run(["vvp", f"{d}/a"], capture_output=True, text=True, cwd=d, timeout=120).stdout
    finally:
        shutil.rmtree(d, ignore_errors=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="bench"); ap.add_argument("--seed", type=int, default=7)
    a = ap.parse_args()
    specs = []
    for task in TASKS:
        rng = random.Random(f"{a.seed}-{task}")
        mod, stim, ev, ow = build_decoder(task, rng)
        d = TASKS[task]
        iports = [("in_valid", 1), ("in_sop", 1), ("in_data", 8)]
        tb = make_tb(mod, iports, ow, stim, ev, d["L"])
        muts = {"lat_plus1": emit_dec(task, d["L"] + 1), "type": emit_dec(task, bug="type"), "len": emit_dec(task, bug="len"),
                "func": emit_dec(task, bug="func"), "noreset": emit_dec(task, bug="noreset")}
        specs.append((task, description(task), emit_dec(task), tb, muts, {"lat_plus1": "LAT"}))
    rng = random.Random(f"{a.seed}-DISPATCH")
    mod, stim, ev, ow = build_dispatch(rng)
    tb = make_tb(mod, [("in_valid", 1), ("in_sop", 1), ("in_data", 8)], ow, stim, ev, 2)
    specs.append(("ITCH_DISPATCH", description("ITCH_DISPATCH"), emit_dispatch(), tb,
                  {"lat_plus1": emit_dispatch(3), "lat_minus1": emit_dispatch(1), "type": emit_dispatch(bug="type"),
                   "len": emit_dispatch(bug="len"), "func": emit_dispatch(bug="func"), "noreset": emit_dispatch(bug="noreset")}, {}))
    rng = random.Random(f"{a.seed}-BBO")
    mod, stim, ev, ow = build_bbo(rng)
    tb = make_tb(mod, [("ev_valid", 1), ("ev_is_buy", 1), ("ev_price", 32)], ow, stim, ev, 1)
    specs.append(("ITCH_BBO", description("ITCH_BBO"), emit_bbo(), tb,
                  {"lat_plus1": emit_bbo(2), "minmax": emit_bbo(bug="minmax"), "ask_init": emit_bbo(bug="ask_init"),
                   "noreset": emit_bbo(bug="noreset")}, {}))
    allok = True
    for task, desc, gold, tb, muts, _ in specs:
        d = f"{a.out}/{task}"
        os.makedirs(f"{d}/mutants", exist_ok=True)
        open(f"{d}/design_description.txt", "w").write(desc)
        open(f"{d}/golden.v", "w").write(gold)
        open(f"{d}/testbench.v", "w").write(tb)
        g = run(gold, tb)
        gok = "ALL TESTS PASSED" in g and "TIMEOUT" not in g
        line = f"{task:14s} golden={'PASS' if gok else 'FAIL'}"
        if not gok:
            allok = False; line += "  " + g[-300:].replace("\n", " | ")
        for name, mv in muts.items():
            open(f"{d}/mutants/{name}.v", "w").write(mv)
            r = run(mv, tb)
            f = "FUNC FAIL" in r or "COMPILE" in r
            l = "LATENCY FAIL" in r
            killed = "ALL TESTS PASSED" not in r
            if not killed:
                allok = False
            line += f"  {name}:{'killed' if killed else 'SURVIVED'}({'F' if f else '-'}{'L' if l else '-'})"
        print(line)
    print("ALL OK" if allok else "PROBLEMS")


if __name__ == "__main__":
    main()
