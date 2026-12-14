"""Shared helpers for the TickRTL training-data generator."""
import math
import re


def clog2(n):
    return max(1, math.ceil(math.log2(n)))


def mask(w):
    return (1 << w) - 1


def to_signed(v, w):
    v &= mask(w)
    return v - (1 << w) if v >> (w - 1) else v


def sat_signed(v, w):
    return max(-(1 << (w - 1)), min((1 << (w - 1)) - 1, v))


def subst(template, **kw):
    """Replace $TOKEN placeholders; unknown $tokens ($signed, $clog2 ...) are left alone."""
    def rep(m):
        k = m.group(1)
        return str(kw[k]) if k in kw else m.group(0)
    return re.sub(r"\$([A-Za-z_]\w*)", rep, template)


def rand_val(rng, w, corner_p=0.35):
    m = mask(w)
    if rng.random() < corner_p:
        return rng.choice([0, 1, m, m - 1, 1 << (w - 1), (1 << (w - 1)) - 1, (1 << (w - 1)) + 1]) & m
    return rng.randrange(1 << w)


def reset_pattern(rng, T, n_mid=2):
    r = [0, 0] + [1] * (T - 2)
    mids = []
    for _ in range(n_mid):
        t = rng.randrange(25, T - 15)
        r[t] = 0
        mids.append(t)
    return r, sorted(mids)


def pipe_model(stim, L, fn, out_names, valid_name, in_valid=None):
    """Reference model of 'registered function with valid': L register stages, exact latency L.
    stim entries need 'rst_n' and 'in_valid'; fn(stim_entry) -> dict of output values."""
    stages = [(0, None)] * L
    exp = []
    for s in stim:
        if not s["rst_n"]:
            stages = [(0, None)] * L
        else:
            entry = (1, fn(s)) if s[in_valid or "in_valid"] else (0, None)
            stages = [entry] + stages[:-1]
        v, d = stages[-1]
        e = {valid_name: v}
        for n in out_names:
            e[n] = d[n] if v else None
        exp.append(e)
    return exp


# ---------------------------------------------------------------- description text
def when_text(L, what="the input"):
    if L == 1:
        return f"immediately after the accept edge of {what} (one register stage)"
    return f"after rising edge number {L}, counting the accept edge of {what} as edge 1 ({L} register stages in total)"


def timing_block(variant, L, valid, unit, when, data_phrase="the data outputs are correct",
                 extra_lines=()):
    if variant == 0:
        lines = [
            "Timing contract:",
            '  - Inputs are sampled at the rising edge of clk. The "accept edge" of an input is the',
            "    rising edge at which the design samples it.",
            "  - Latency L counts rising edges, with the accept edge as edge 1. L = 0 means",
            "    combinational, L = 1 means the output comes from a register and is visible",
            "    right after the accept edge, L = 2 means one more register stage, and so on.",
            "    The latency must be exact. Earlier or later is wrong.",
            f"  - Latency L = {L}: {valid} is high, and {data_phrase}, {when}.",
            f"  - {valid} is a single-cycle pulse, exactly one pulse per accepted {unit}.",
            f"  - Initiation interval II = 1: a new {unit} may be accepted on every cycle, and each",
            "    one produces its own result at the same latency.",
            f"  - Reset (rst_n = 0, synchronous): {valid} is 0 and everything still in flight is",
            "    discarded. No input is accepted while rst_n = 0.",
            f"  - Data outputs only need to be correct in the cycle where {valid} = 1.",
        ]
    else:
        lines = [
            "Timing contract:",
            "  - The design samples its inputs on the rising edge of clk. That edge is the accept edge",
            "    and counts as cycle 1.",
            f"  - Exact latency {L}: the result is visible {when}. A result that appears one cycle",
            "    early or late violates the contract.",
            f"  - {valid} goes high for exactly one cycle per accepted {unit}, and {data_phrase}.",
            f"  - Throughput is one {unit} per cycle (II = 1) at the same fixed latency.",
            f"  - Synchronous active-low reset (rst_n): while it is 0 no input is accepted, {valid} is 0,",
            "    and any result still in the pipeline is dropped.",
            f"  - Data outputs are don't-care whenever {valid} = 0.",
        ]
    lines += list(extra_lines)
    return "\n".join(lines)


def port_lines(ports):
    """ports: list of (dir, names_or_name, width, comment). width 1 -> no range."""
    out = []
    for d, name, w, c in ports:
        if w == 1:
            rng_ = ""
        elif isinstance(w, str):
            rng_ = f"[{w}] "
        else:
            rng_ = f"[{w-1}:0] "
        kind = "input " if d == "input" else "output"
        out.append(f"  - {kind} {rng_}{name}" + (f"    // {c}" if c else ""))
    return "\n".join(out)


def make_description(purpose, module, params, ports_text, spec_lines, timing):
    t = [purpose, "", f"Module name: {module}"]
    if params:
        t.append("Parameters:")
        t += [f"  - {n} = {v}    // {c}" for n, v, c in params]
    t.append("")
    t.append("Ports:")
    t.append(ports_text)
    t.append("")
    t.append("Functional specification:")
    t += [f"  - {s}" for s in spec_lines]
    t.append("")
    t.append(timing)
    return "\n".join(t) + "\n"


# ---------------------------------------------------------------- verilog helpers
def delay_stages(valid_prev, data_prev, start, L, vname="v", dname="d", width=None, reset=True):
    """Emit identity register stages from stage `start`+1 .. L. Returns (decl, always_lines, v_last, d_last).
    data_prev: list of (name_prefix, width) pairs; stage k reg for prefix 'y' is y_k."""
    decl, body_v, body_d = [], [], []
    pv = valid_prev
    pd = {n: f"{n}_{start}" for n, _ in data_prev}
    for k in range(start + 1, L + 1):
        decl.append(f"  reg v_{k};")
        body_v.append(f"v_{k} <= {pv};")
        pv = f"v_{k}"
        for n, w in data_prev:
            decl.append(f"  reg [{w-1}:0] {n}_{k};")
            body_d.append(f"{n}_{k} <= {pd[n]};")
            pd[n] = f"{n}_{k}"
    return decl, body_v, body_d, pv, pd


def valid_reset_block(vregs, noreset=False, extra_reset=()):
    """Always block for valid regs (with synchronous reset) given list of (reg, next_expr)."""
    lines = ["  always @(posedge clk) begin"]
    if noreset:
        for r, e in vregs:
            lines.append(f"    {r} <= {e};")
    else:
        lines.append("    if (!rst_n) begin")
        for r, _ in vregs:
            lines.append(f"      {r} <= 1'b0;")
        for e in extra_reset:
            lines.append(f"      {e}")
        lines.append("    end else begin")
        for r, e in vregs:
            lines.append(f"      {r} <= {e};")
        lines.append("    end")
    lines.append("  end")
    return lines


def pipe_tail(L, iv, stage1, out_valid, out_map, noreset=False):
    """Registers for a 'compute in stage 1, then delay' pipeline of L stages with valid.
    stage1: [(name, width, expr)] registered at stage 1 as name_1; out_map: [(port, name)]."""
    lines = []
    for k in range(1, L + 1):
        lines.append(f"  reg v_{k};")
        for n, w, _ in stage1:
            lines.append(f"  reg [{w-1}:0] {n}_{k};" if w > 1 else f"  reg {n}_{k};")
    vregs = [("v_1", iv)] + [(f"v_{k}", f"v_{k-1}") for k in range(2, L + 1)]
    lines += valid_reset_block(vregs, noreset)
    lines.append("  always @(posedge clk) begin")
    for n, w, e in stage1:
        lines.append(f"    {n}_1 <= {e};")
    for k in range(2, L + 1):
        for n, _, _ in stage1:
            lines.append(f"    {n}_{k} <= {n}_{k-1};")
    lines.append("  end")
    lines.append(f"  assign {out_valid} = v_{L};")
    for port, n in out_map:
        lines.append(f"  assign {port} = {n}_{L};")
    return lines


def mutant_ok_list():
    return ("lat+1", "lat-1", "func", "noreset")


class Problem:
    def __init__(self, family, params, module, description, golden, tb, mutants, L, signature):
        self.family = family
        self.params = params
        self.module = module
        self.description = description
        self.golden = golden
        self.tb = tb
        self.mutants = mutants      # name -> verilog that the testbench must reject
        self.L = L
        self.signature = signature
