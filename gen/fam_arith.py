"""Families: pipe_arith, fx_mul, fx_resize (pipelined integer / fixed-point datapaths)."""
from common import (Problem, clog2, mask, to_signed, sat_signed, subst, rand_val, reset_pattern,
                    pipe_model, timing_block, when_text, port_lines, make_description,
                    pipe_tail, valid_reset_block)
from tbgen import make_tb

STYLES2 = [
    dict(iv="in_valid", a="a", b="b", ov="out_valid", y="y"),
    dict(iv="valid_in", a="x0", b="x1", ov="valid_out", y="result"),
    dict(iv="vld_i", a="op_a", b="op_b", ov="vld_o", y="res"),
]
STYLES1 = [
    dict(iv="in_valid", d="din", ov="out_valid", y="dout"),
    dict(iv="valid_in", d="data_in", ov="valid_out", y="data_out"),
    dict(iv="vld_i", d="x", ov="vld_o", y="y"),
]


def stim_2op(rng, S, wa, wb, T=220, extra_corners=()):
    rst, mids = reset_pattern(rng, T)
    b0 = max(5, mids[0] - 6)
    stim = []
    for t in range(T):
        iv = 1 if b0 <= t < b0 + 16 else int(rng.random() < 0.65)
        if rst[t] == 0 and t >= 2:
            iv = 1
        stim.append({"rst_n": rst[t], S["iv"]: iv, S["a"]: rand_val(rng, wa), S[S.get("bk", "b")]: rand_val(rng, wb)})
    return stim, rst


def overwrite_corners(stim, rst, S, pairs, start=40, step=3):
    t = start
    for (x, y) in pairs:
        while t < len(stim) - 2 and rst[t] == 0:
            t += 1
        stim[t][S["iv"]] = 1
        stim[t][S["a"]] = x
        stim[t][S["b"]] = y
        t += step


# ===================================================================== A: pipe_arith
class PipeArith:
    name = "pipe_arith"
    OPS = ["sat_add_u", "sat_sub_u", "sat_add_s", "sat_sub_s", "abs_diff_u", "avg_floor_u", "mul_lo_u"]
    PURPOSE = {
        "sat_add_u": "Design a pipelined unsigned saturating adder.",
        "sat_sub_u": "Design a pipelined unsigned saturating subtractor (result never goes below zero).",
        "sat_add_s": "Design a pipelined signed saturating adder.",
        "sat_sub_s": "Design a pipelined signed saturating subtractor.",
        "abs_diff_u": "Design a pipelined absolute-difference unit for unsigned operands.",
        "avg_floor_u": "Design a pipelined unit that averages two unsigned values without overflow.",
        "mul_lo_u": "Design a pipelined unsigned multiplier that keeps the low half of the product.",
    }
    SPEC = {
        "sat_add_u": ["$A, $B and $Y are unsigned W-bit numbers.",
                      "$Y = $A + $B. If the true sum is larger than 2^W - 1, $Y saturates to 2^W - 1 (all ones)."],
        "sat_sub_u": ["$A, $B and $Y are unsigned W-bit numbers.",
                      "$Y = $A - $B. If $A < $B, $Y saturates to 0."],
        "sat_add_s": ["$A, $B and $Y are signed two's-complement W-bit numbers.",
                      "$Y = $A + $B. On overflow $Y saturates to the largest positive value (2^(W-1) - 1) if the true sum is positive,",
                      "or to the most negative value (-2^(W-1)) if it is negative."],
        "sat_sub_s": ["$A, $B and $Y are signed two's-complement W-bit numbers.",
                      "$Y = $A - $B. On overflow $Y saturates to the largest positive value (2^(W-1) - 1) if the true difference is positive,",
                      "or to the most negative value (-2^(W-1)) if it is negative."],
        "abs_diff_u": ["$A, $B and $Y are unsigned W-bit numbers.",
                       "$Y = |$A - $B|, the absolute difference (it always fits in W bits)."],
        "avg_floor_u": ["$A, $B and $Y are unsigned W-bit numbers.",
                        "$Y = floor(($A + $B) / 2). The sum must not overflow: use W+1 bits internally."],
        "mul_lo_u": ["$A, $B and $Y are unsigned W-bit numbers.",
                     "$Y = ($A * $B) mod 2^W, the low W bits of the full unsigned product."],
    }

    def sample_params(self, rng):
        op = rng.choice(self.OPS)
        L = rng.choice([1, 2, 3, 4])
        if op == "mul_lo_u" and L == 1:
            L = rng.choice([2, 3, 4])
        return dict(op=op, W=rng.choice([6, 8, 10, 12, 16, 20, 24, 32]), L=L, style=rng.randrange(3))

    def signature(self, p):
        return (p["op"], p["W"], p["L"])

    @staticmethod
    def comb(op, bug):
        if op == "sat_add_u":
            if bug == "func":
                return ["  wire [W-1:0] r = $A + $B;"]
            return ["  wire [W:0] sum = $A + $B;", "  wire [W-1:0] r = sum[W] ? {W{1'b1}} : sum[W-1:0];"]
        if op == "sat_sub_u":
            if bug == "func":
                return ["  wire [W-1:0] r = $A - $B;"]
            return ["  wire [W-1:0] r = ($A >= $B) ? ($A - $B) : {W{1'b0}};"]
        if op in ("sat_add_s", "sat_sub_s"):
            add = op == "sat_add_s"
            if bug == "func":
                return ["  wire [W-1:0] r = $A %s $B;" % ("+" if add else "-")]
            ovf = ("($A[W-1] == $B[W-1]) && (s[W-1] != $A[W-1])" if add
                   else "($A[W-1] != $B[W-1]) && (s[W-1] != $A[W-1])")
            return [f"  wire [W-1:0] s = $A {'+' if add else '-'} $B;",
                    f"  wire ovf = {ovf};",
                    "  wire [W-1:0] r = ovf ? ($A[W-1] ? {1'b1, {(W-1){1'b0}}} : {1'b0, {(W-1){1'b1}}}) : s;"]
        if op == "abs_diff_u":
            if bug == "func":
                return ["  wire [W-1:0] r = $A - $B;"]
            return ["  wire [W-1:0] r = ($A >= $B) ? ($A - $B) : ($B - $A);"]
        if op == "avg_floor_u":
            if bug == "func":
                return ["  wire [W-1:0] sm = $A + $B;", "  wire [W-1:0] r = sm >> 1;"]
            return ["  wire [W:0] sum = $A + $B;", "  wire [W-1:0] r = sum[W:1];"]
        if op == "mul_lo_u":
            r = "pr[W-1:0] ^ 1'b1" if bug == "func" else "pr[W-1:0]"
            return ["  wire [2*W-1:0] pr = $A * $B;", f"  wire [W-1:0] r = {r};"]
        raise ValueError(op)

    def emit(self, p, extra=0, bug=None, Lover=None):
        S = STYLES2[p["style"]]
        L = (Lover or p["L"]) + extra
        mod = p["op"]
        lines = [f"module {mod} #(parameter W = {p['W']}) (",
                 "    input clk,", "    input rst_n,", f"    input {S['iv']},",
                 f"    input [W-1:0] {S['a']},", f"    input [W-1:0] {S['b']},",
                 f"    output {S['ov']},", f"    output [W-1:0] {S['y']}", ");"]
        lines += [subst(l, A=S["a"], B=S["b"]) for l in self.comb(p["op"], bug)]
        lines += pipe_tail(L, S["iv"], [("y", p["W"], "r")], S["ov"], [(S["y"], "y")], noreset=(bug == "noreset"))
        lines.append("endmodule")
        return "\n".join(lines) + "\n"

    def fn(self, p):
        W, op = p["W"], p["op"]
        m = mask(W)
        S = STYLES2[p["style"]]

        def f(s):
            a, b = s[S["a"]], s[S["b"]]
            if op == "sat_add_u":
                y = min(a + b, m)
            elif op == "sat_sub_u":
                y = max(a - b, 0)
            elif op == "sat_add_s":
                y = sat_signed(to_signed(a, W) + to_signed(b, W), W) & m
            elif op == "sat_sub_s":
                y = sat_signed(to_signed(a, W) - to_signed(b, W), W) & m
            elif op == "abs_diff_u":
                y = abs(a - b)
            elif op == "avg_floor_u":
                y = (a + b) >> 1
            else:
                y = (a * b) & m
            return {S["y"]: y}
        return f

    def build(self, p, rng, variant):
        S = STYLES2[p["style"]]
        W, L = p["W"], p["L"]
        stim, rst = stim_2op(rng, S, W, W)
        mid = (1 << (W - 1))
        m = mask(W)
        overwrite_corners(stim, rst, S, [(m, m), (0, 0), (m, 1), (0, m), (mid, mid), (mid - 1, 1), (mid, m), (1, mid), (m, mid - 1)])
        exp = pipe_model(stim, L, self.fn(p), [S["y"]], S["ov"], S["iv"])
        in_ports = [(S["iv"], 1), (S["a"], W), (S["b"], W)]
        out_ports = [(S["ov"], 1), (S["y"], W)]
        tb = make_tb(p["op"], in_ports, out_ports, stim, exp)
        spec = [subst(x, A=S["a"], B=S["b"], Y=S["y"]) for x in self.SPEC[p["op"]]]
        ports = port_lines([("input", "clk, rst_n", 1, ""), ("input", S["iv"], 1, "operands are valid this cycle"),
                            ("input", S["a"], "W-1:0", "first operand"), ("input", S["b"], "W-1:0", "second operand"),
                            ("output", S["ov"], 1, "result is valid"), ("output", S["y"], "W-1:0", "result")])
        timing = timing_block(variant, L, S["ov"], "operand pair", when_text(L, "the operands"),
                              f"{S['y']} is correct")
        desc = make_description(self.PURPOSE[p["op"]], p["op"], [("W", p["W"], "operand width in bits")], ports, spec, timing)
        golden = self.emit(p)
        mut = {"lat+1": self.emit(p, extra=1), "func": self.emit(p, bug="func"), "noreset": self.emit(p, bug="noreset")}
        if L >= 2:
            mut["lat-1"] = self.emit(p, Lover=L - 1)
        return Problem(self.name, p, p["op"], desc, golden, tb, mut, L, self.signature(p))


# ===================================================================== B: fx_mul
SAT_FUNC = """  function [$WO-1:0] sat64;
    input signed [63:0] v;
    begin
      if (v > MAXV) sat64 = {1'b0, {($WO-1){1'b1}}};
      else if (v < MINV) sat64 = {1'b1, {($WO-1){1'b0}}};
      else sat64 = v[$WO-1:0];
    end
  endfunction"""
NOSAT_FUNC = """  function [$WO-1:0] sat64;
    input signed [63:0] v;
    begin
      sat64 = v[$WO-1:0];
    end
  endfunction"""


class FxMul:
    name = "fx_mul"

    def sample_params(self, rng):
        W = rng.choice([8, 10, 12, 16, 18, 24])
        return dict(W=W, F=rng.randint(2, W - 2), rnd=rng.randrange(2), L=rng.choice([1, 2, 3]), style=rng.randrange(3))

    def signature(self, p):
        return (p["W"], p["F"], p["rnd"], p["L"])

    def emit(self, p, extra=0, bug=None, Lover=None):
        S = STYLES2[p["style"]]
        W, F = p["W"], p["F"]
        core = Lover or p["L"]
        L = core + extra
        rc_cond = "(RND == 0 && F > 0)" if bug == "rnd" else "(RND != 0 && F > 0)"
        head = [f"module fx_mul #(parameter W = {W}, parameter F = {F}, parameter RND = {p['rnd']}) (",
                "    input clk,", "    input rst_n,", f"    input {S['iv']},",
                f"    input signed [W-1:0] {S['a']},", f"    input signed [W-1:0] {S['b']},",
                f"    output {S['ov']},", f"    output [W-1:0] {S['y']}", ");",
                "  localparam signed [63:0] MAXV = (64'sd1 <<< (W-1)) - 64'sd1;",
                "  localparam signed [63:0] MINV = -(64'sd1 <<< (W-1));",
                f"  localparam signed [63:0] RC = {rc_cond} ? (64'sd1 <<< (F-1)) : 64'sd0;"]
        head.append(subst(NOSAT_FUNC if bug == "nosat" else SAT_FUNC, WO="W"))
        a, b = S["a"], S["b"]
        body = []
        if core == 1:
            body += [f"  wire signed [2*W-1:0] p_c = {a} * {b};",
                     "  wire signed [63:0] sh_c = (p_c + RC) >>> F;"]
            stage1 = ("y", "sat64(sh_c)")
            regs = [("y", W, None)]
        elif core == 2:
            body += ["  reg signed [2*W-1:0] p_1;",
                     "  wire signed [63:0] sh_c = (p_1 + RC) >>> F;"]
        else:
            body += ["  reg signed [2*W-1:0] p_1;", "  reg signed [63:0] sh_2;"]
        vregs = [("v_1", S["iv"])] + [(f"v_{k}", f"v_{k-1}") for k in range(2, L + 1)]
        regs = [f"  reg v_{k};" for k in range(1, L + 1)]
        regs += [f"  reg [W-1:0] y_{k};" for k in range(core, L + 1)]
        body += regs
        body += valid_reset_block(vregs, noreset=(bug == "noreset"))
        body.append("  always @(posedge clk) begin")
        if core == 1:
            body.append("    y_1 <= sat64(sh_c);")
        elif core == 2:
            body.append(f"    p_1 <= {a} * {b};")
            body.append("    y_2 <= sat64(sh_c);")
        else:
            body.append(f"    p_1 <= {a} * {b};")
            body.append("    sh_2 <= (p_1 + RC) >>> F;")
            body.append("    y_3 <= sat64(sh_2);")
        for k in range(core + 1, L + 1):
            body.append(f"    y_{k} <= y_{k-1};")
        body.append("  end")
        body.append(f"  assign {S['ov']} = v_{L};")
        body.append(f"  assign {S['y']} = y_{L};")
        return "\n".join(head + body + ["endmodule"]) + "\n"

    def build(self, p, rng, variant):
        S = STYLES2[p["style"]]
        W, F, L, rnd = p["W"], p["F"], p["L"], p["rnd"]
        m = mask(W)

        def f(s):
            prod = to_signed(s[S["a"]], W) * to_signed(s[S["b"]], W)
            if rnd:
                prod += 1 << (F - 1)
            return {S["y"]: sat_signed(prod >> F, W) & m}
        stim, rst = stim_2op(rng, S, W, W)
        mn, mx = 1 << (W - 1), (1 << (W - 1)) - 1
        one = 1 << F
        overwrite_corners(stim, rst, S, [(mn, mn), (mn, mx), (mx, mx), (0, mx), (one, one), (m, one), (mn, one), (m, m), (1, 1), (mx, mn)])
        exp = pipe_model(stim, L, f, [S["y"]], S["ov"], S["iv"])
        tb = make_tb("fx_mul", [(S["iv"], 1), (S["a"], W), (S["b"], W)], [(S["ov"], 1), (S["y"], W)], stim, exp)
        ports = port_lines([("input", "clk, rst_n", 1, ""), ("input", S["iv"], 1, "operands are valid this cycle"),
                            ("input", S["a"], "W-1:0", "signed fixed-point operand"),
                            ("input", S["b"], "W-1:0", "signed fixed-point operand"),
                            ("output", S["ov"], 1, "result is valid"), ("output", S["y"], "W-1:0", "signed fixed-point result")])
        rnd_line = ("Rounding (RND = 1): add 2^(F-1) to the full product before the shift (round half up)." if rnd
                    else "Truncation (RND = 0): no rounding constant is added, so the shift floors the product.")
        spec = [f"{S['a']}, {S['b']} and {S['y']} are signed two's-complement fixed-point numbers with W total bits and F fractional bits.",
                f"Full product p = {S['a']} * {S['b']}, a signed 2W-bit value with 2F fractional bits.",
                rnd_line,
                f"The product is then shifted right by F bits with an arithmetic shift, giving {S['y']} in the same format as the inputs.",
                "Saturation: if the shifted result does not fit in W signed bits, it is clamped to the largest positive value",
                "(2^(W-1) - 1) or the most negative value (-2^(W-1))."]
        timing = timing_block(variant, L, S["ov"], "operand pair", when_text(L, "the operands"), f"{S['y']} is correct")
        desc = make_description("Design a pipelined signed fixed-point multiplier with rounding and saturation.", "fx_mul",
                                [("W", W, "total bits per value"), ("F", F, "fractional bits"),
                                 ("RND", rnd, "0 = truncate, 1 = round half up")], ports, spec, timing)
        mut = {"lat+1": self.emit(p, extra=1), "nosat": self.emit(p, bug="nosat"), "rnd": self.emit(p, bug="rnd"),
               "noreset": self.emit(p, bug="noreset")}
        if L >= 2:
            mut["lat-1"] = self.emit(p, Lover=L - 1)
        return Problem(self.name, p, "fx_mul", desc, self.emit(p), tb, mut, L, self.signature(p))


# ===================================================================== C: fx_resize
class FxResize:
    name = "fx_resize"

    def sample_params(self, rng):
        while True:
            WI, WO = rng.choice([8, 10, 12, 16, 18, 20, 24]), rng.choice([8, 10, 12, 16, 18, 20, 24])
            FI, FO = rng.randint(0, WI - 2), rng.randint(0, WO - 2)
            if (WI, FI) != (WO, FO) and abs(FI - FO) <= 14:
                return dict(WI=WI, FI=FI, WO=WO, FO=FO, rnd=rng.randrange(2), L=rng.choice([1, 2]), style=rng.randrange(3))

    def signature(self, p):
        return (p["WI"], p["FI"], p["WO"], p["FO"], p["rnd"], p["L"])

    @staticmethod
    def shifts(p):
        sh = p["FI"] - p["FO"]
        return (sh if sh > 0 else 0), (-sh if sh < 0 else 0)

    def can_overflow(self, p):
        rs, ls = self.shifts(p)
        rc = (1 << (rs - 1)) if (p["rnd"] and rs > 0) else 0
        hi = (((1 << (p["WI"] - 1)) - 1 + rc) >> rs) << ls
        lo = ((-(1 << (p["WI"] - 1)) + rc) >> rs) << ls
        return hi > (1 << (p["WO"] - 1)) - 1 or lo < -(1 << (p["WO"] - 1))

    def emit(self, p, extra=0, bug=None, Lover=None):
        S = STYLES1[p["style"]]
        core = Lover or p["L"]
        L = core + extra
        rc_cond = "(RND == 0 && RS > 0)" if bug == "rnd" else "(RND != 0 && RS > 0)"
        head = [f"module fx_resize #(parameter WI = {p['WI']}, parameter FI = {p['FI']}, parameter WO = {p['WO']},",
                f"                  parameter FO = {p['FO']}, parameter RND = {p['rnd']}) (",
                "    input clk,", "    input rst_n,", f"    input {S['iv']},",
                f"    input signed [WI-1:0] {S['d']},", f"    output {S['ov']},", f"    output [WO-1:0] {S['y']}", ");",
                "  localparam integer SHIFT = FI - FO;",
                "  localparam integer RS = (SHIFT > 0) ? SHIFT : 0;",
                "  localparam integer LS = (SHIFT < 0) ? -SHIFT : 0;",
                "  localparam integer RSM1 = (RS > 0) ? RS - 1 : 0;",
                f"  localparam signed [63:0] RC = {rc_cond} ? (64'sd1 <<< RSM1) : 64'sd0;",
                "  localparam signed [63:0] MAXV = (64'sd1 <<< (WO-1)) - 64'sd1;",
                "  localparam signed [63:0] MINV = -(64'sd1 <<< (WO-1));"]
        head.append(subst(NOSAT_FUNC if bug == "nosat" else SAT_FUNC, WO="WO"))
        d = S["d"]
        body = [f"  wire signed [63:0] xw = {d};"]
        vregs = [("v_1", S["iv"])] + [(f"v_{k}", f"v_{k-1}") for k in range(2, L + 1)]
        body += [f"  reg v_{k};" for k in range(1, L + 1)]
        body += [f"  reg [WO-1:0] y_{k};" for k in range(core, L + 1)]
        if core == 1:
            body.append("  wire signed [63:0] sh_c = ((xw + RC) >>> RS) <<< LS;")
        else:
            body.append("  reg signed [63:0] sh_1;")
        body += valid_reset_block(vregs, noreset=(bug == "noreset"))
        body.append("  always @(posedge clk) begin")
        if core == 1:
            body.append("    y_1 <= sat64(sh_c);")
        else:
            body.append("    sh_1 <= ((xw + RC) >>> RS) <<< LS;")
            body.append("    y_2 <= sat64(sh_1);")
        for k in range(core + 1, L + 1):
            body.append(f"    y_{k} <= y_{k-1};")
        body.append("  end")
        body.append(f"  assign {S['ov']} = v_{L};")
        body.append(f"  assign {S['y']} = y_{L};")
        return "\n".join(head + body + ["endmodule"]) + "\n"

    def build(self, p, rng, variant):
        S = STYLES1[p["style"]]
        WI, FI, WO, FO, rnd, L = p["WI"], p["FI"], p["WO"], p["FO"], p["rnd"], p["L"]
        rs, ls = self.shifts(p)

        def f(s):
            x = to_signed(s[S["d"]], WI)
            if rs:
                x = (x + ((1 << (rs - 1)) if rnd else 0)) >> rs
            x <<= ls
            return {S["y"]: sat_signed(x, WO) & mask(WO)}
        import random as _r
        T = 220
        rst, mids = reset_pattern(rng, T)
        b0 = max(5, mids[0] - 6)
        stim = []
        for t in range(T):
            iv = 1 if b0 <= t < b0 + 16 else int(rng.random() < 0.65)
            if rst[t] == 0 and t >= 2:
                iv = 1
            stim.append({"rst_n": rst[t], S["iv"]: iv, S["d"]: rand_val(rng, WI, 0.4)})
        t = 40
        for v in [1 << (WI - 1), (1 << (WI - 1)) - 1, 0, mask(WI), 1, (1 << (WI - 1)) + 1, (1 << (WI - 1)) - 2]:
            while t < T - 2 and rst[t] == 0:
                t += 1
            stim[t][S["iv"]] = 1
            stim[t][S["d"]] = v
            t += 3
        exp = pipe_model(stim, L, f, [S["y"]], S["ov"], S["iv"])
        tb = make_tb("fx_resize", [(S["iv"], 1), (S["d"], WI)], [(S["ov"], 1), (S["y"], WO)], stim, exp)
        ports = port_lines([("input", "clk, rst_n", 1, ""), ("input", S["iv"], 1, "input is valid this cycle"),
                            ("input", S["d"], "WI-1:0", "signed fixed-point input"),
                            ("output", S["ov"], 1, "output is valid"), ("output", S["y"], "WO-1:0", "signed fixed-point output")])
        sh = FI - FO
        spec = [f"{S['d']} is a signed two's-complement fixed-point number with WI total bits and FI fractional bits.",
                f"{S['y']} is a signed two's-complement fixed-point number with WO total bits and FO fractional bits.",
                "Let SHIFT = FI - FO."]
        if sh > 0:
            if rnd:
                spec.append(f"SHIFT > 0: add 2^(SHIFT-1) (round half up, RND = 1), then shift the value right by SHIFT bits with an arithmetic shift.")
            else:
                spec.append(f"SHIFT > 0: shift the value right by SHIFT bits with an arithmetic shift, without rounding (RND = 0, the result is floored).")
        elif sh < 0:
            spec.append("SHIFT < 0: shift the value left by -SHIFT bits (exact, no rounding; RND has no effect).")
        else:
            spec.append("SHIFT = 0: the value is unchanged before range limiting (RND has no effect).")
        spec.append(f"Saturation: if the result does not fit in WO signed bits, {S['y']} is clamped to the largest positive value")
        spec.append("(2^(WO-1) - 1) or the most negative value (-2^(WO-1)).")
        timing = timing_block(variant, L, S["ov"], "input value", when_text(L, "the input"), f"{S['y']} is correct")
        desc = make_description("Design a pipelined fixed-point format converter with rounding and saturation.", "fx_resize",
                                [("WI", WI, "input width"), ("FI", FI, "input fractional bits"), ("WO", WO, "output width"),
                                 ("FO", FO, "output fractional bits"), ("RND", rnd, "0 = truncate, 1 = round half up")],
                                ports, spec, timing)
        mut = {"lat+1": self.emit(p, extra=1), "noreset": self.emit(p, bug="noreset")}
        if self.can_overflow(p):
            mut["nosat"] = self.emit(p, bug="nosat")
        if rs > 0:
            mut["rnd"] = self.emit(p, bug="rnd")
        if L >= 2:
            mut["lat-1"] = self.emit(p, Lover=L - 1)
        return Problem(self.name, p, "fx_resize", desc, self.emit(p), tb, mut, L, self.signature(p))
