"""Families: delay_line, field_ops, find_first_set, seq_gap, stream_frame_hdr."""
from common import (Problem, clog2, mask, to_signed, subst, rand_val, reset_pattern, pipe_model,
                    timing_block, when_text, port_lines, make_description, pipe_tail, valid_reset_block)
from tbgen import make_tb
from fam_arith import STYLES1


def base_stim(rng, T, fields, p_valid=0.65):
    """fields: dict name->width; returns stim, rst."""
    rst, mids = reset_pattern(rng, T)
    b0 = max(5, mids[0] - 6)
    stim = []
    for t in range(T):
        iv = 1 if b0 <= t < b0 + 16 else int(rng.random() < p_valid)
        if rst[t] == 0 and t >= 2:
            iv = 1
        e = {"rst_n": rst[t], "_iv": iv}
        for n, w in fields.items():
            e[n] = rand_val(rng, w)
        stim.append(e)
    return stim, rst


# ===================================================================== D: delay_line
class DelayLine:
    name = "delay_line"

    def sample_params(self, rng):
        return dict(W=rng.choice([1, 1, 4, 8, 12, 16, 32]), L=rng.randint(1, 9), style=rng.randrange(3))

    def signature(self, p):
        return (p["W"], p["L"])

    def emit(self, p, extra=0, bug=None, Lover=None):
        S = STYLES1[p["style"]]
        L = (Lover or p["L"]) + extra
        W = p["W"]
        dw = "" if W == 1 else "[W-1:0] "
        lines = [f"module delay_line #(parameter W = {W}) (", "    input clk,", "    input rst_n,", f"    input {S['iv']},",
                 f"    input {dw}{S['d']},", f"    output {S['ov']},", f"    output {dw}{S['y']}", ");"]
        r = S["d"] if bug != "func" else (f"~{S['d']}" if W == 1 else f"{S['d']} ^ 1")
        lines += pipe_tail(L, S["iv"], [("y", W, r)], S["ov"], [(S["y"], "y")], noreset=(bug == "noreset"))
        lines.append("endmodule")
        return "\n".join(lines) + "\n"

    def build(self, p, rng, variant):
        S = STYLES1[p["style"]]
        W, L = p["W"], p["L"]
        stim, rst = base_stim(rng, 200 + 6 * L, {S["d"]: W})
        for s in stim:
            s[S["iv"]] = s.pop("_iv")
        f = lambda s: {S["y"]: s[S["d"]]}
        exp = pipe_model(stim, L, f, [S["y"]], S["ov"], S["iv"])
        tb = make_tb("delay_line", [(S["iv"], 1), (S["d"], W)], [(S["ov"], 1), (S["y"], W)], stim, exp)
        wr = "0:0" if W == 1 else "W-1:0"
        ports = port_lines([("input", "clk, rst_n", 1, ""), ("input", S["iv"], 1, "input is valid this cycle"),
                            ("input", S["d"], wr, "data to delay"), ("output", S["ov"], 1, "delayed valid"),
                            ("output", S["y"], wr, "delayed data")])
        spec = [f"Pass {S['d']} through unchanged, delayed by exactly {L} clock cycle(s), together with its valid flag.",
                "The data value must not be modified. Several valid cycles in a row must all be delayed independently (II = 1)."]
        timing = timing_block(variant, L, S["ov"], "input sample", when_text(L, "the input"), f"{S['y']} is correct")
        desc = make_description("Design a valid-qualified delay line (a pure latency element).", "delay_line",
                                [("W", W, "data width")], ports, spec, timing)
        mut = {"lat+1": self.emit(p, extra=1), "func": self.emit(p, bug="func"), "noreset": self.emit(p, bug="noreset")}
        if L >= 2:
            mut["lat-1"] = self.emit(p, Lover=L - 1)
        return Problem(self.name, p, "delay_line", desc, self.emit(p), tb, mut, L, self.signature(p))


# ===================================================================== E: field_ops
class FieldOps:
    name = "field_ops"
    OPS = ["extract_u", "extract_s", "byte_swap", "bit_reverse"]

    def sample_params(self, rng):
        op = rng.choice(self.OPS)
        if op in ("extract_u", "extract_s"):
            W = rng.choice([16, 24, 32, 48, 64])
            wd = rng.randint(3, min(20, W - 2))
            lsb = rng.randint(1, W - wd - 1)
            p = dict(op=op, W=W, lsb=lsb, wd=wd)
        elif op == "byte_swap":
            p = dict(op=op, W=rng.choice([16, 24, 32, 48, 64]), lsb=0, wd=0)
        else:
            p = dict(op=op, W=rng.choice([8, 12, 16, 24, 32]), lsb=0, wd=0)
        p["L"] = rng.randint(1, 3)
        p["style"] = rng.randrange(3)
        return p

    def signature(self, p):
        return (p["op"], p["W"], p["lsb"], p["wd"], p["L"])

    def out_w(self, p):
        return p["wd"] if p["op"] == "extract_u" else (p["wd"] if p["op"] == "extract_s" else p["W"])

    def comb(self, p, bug):
        op, W, lsb, wd = p["op"], p["W"], p["lsb"], p["wd"]
        d = "$D"
        if op == "extract_u":
            lo = lsb + 1 if bug == "func" else lsb
            return [f"  wire [{wd-1}:0] r = {d}[{lo + wd - 1}:{lo}];"]
        if op == "extract_s":
            if bug == "func":
                return [f"  wire [{wd-1}:0] r = {d}[{lsb + wd - 1}:{lsb}];", ]
            return [f"  wire [{wd-1}:0] r = {d}[{lsb + wd - 1}:{lsb}];"]
        if op == "byte_swap":
            if bug == "func":
                return [f"  wire [W-1:0] r = {d};"]
            nb = W // 8
            parts = ", ".join(f"{d}[{8*i+7}:{8*i}]" for i in range(nb))
            return [f"  wire [W-1:0] r = {{{parts}}};"]
        if bug == "func":
            return [f"  wire [W-1:0] r = {d};"]
        parts = ", ".join(f"{d}[{i}]" for i in range(W))
        return [f"  wire [W-1:0] r = {{{parts}}};"]

    def emit(self, p, extra=0, bug=None, Lover=None):
        S = STYLES1[p["style"]]
        L = (Lover or p["L"]) + extra
        W = p["W"]
        # extract_s has output width WO = wd? we sign-extend to W bits
        ow = W if p["op"] != "extract_u" else p["wd"]
        lines = [f"module field_ops #(parameter W = {W}) (", "    input clk,", "    input rst_n,", f"    input {S['iv']},",
                 f"    input [W-1:0] {S['d']},", f"    output {S['ov']},", f"    output [{ow-1}:0] {S['y']}", ");"]
        if p["op"] == "extract_s":
            wd, lsb = p["wd"], p["lsb"]
            if bug == "func":
                body = [f"  wire [W-1:0] r = {{{{(W-{wd}){{1'b0}}}}, {S['d']}[{lsb+wd-1}:{lsb}]}};"]
            else:
                body = [f"  wire [{wd-1}:0] fld = {S['d']}[{lsb+wd-1}:{lsb}];",
                        f"  wire [W-1:0] r = {{{{(W-{wd}){{fld[{wd-1}]}}}}, fld}};"]
            lines += body
        else:
            lines += [subst(l, D=S["d"]) for l in self.comb(p, bug)]
        lines += pipe_tail(L, S["iv"], [("y", ow, "r")], S["ov"], [(S["y"], "y")], noreset=(bug == "noreset"))
        lines.append("endmodule")
        return "\n".join(lines) + "\n"

    def build(self, p, rng, variant):
        S = STYLES1[p["style"]]
        op, W, lsb, wd, L = p["op"], p["W"], p["lsb"], p["wd"], p["L"]
        ow = W if op != "extract_u" else wd

        def f(s):
            x = s[S["d"]]
            if op == "extract_u":
                y = (x >> lsb) & mask(wd)
            elif op == "extract_s":
                y = to_signed((x >> lsb) & mask(wd), wd) & mask(W)
            elif op == "byte_swap":
                y = int.from_bytes(x.to_bytes(W // 8, "big"), "little")
            else:
                y = int(format(x, f"0{W}b")[::-1], 2)
            return {S["y"]: y}
        stim, rst = base_stim(rng, 220, {S["d"]: W})
        for s in stim:
            s[S["iv"]] = s.pop("_iv")
        exp = pipe_model(stim, L, f, [S["y"]], S["ov"], S["iv"])
        tb = make_tb("field_ops", [(S["iv"], 1), (S["d"], W)], [(S["ov"], 1), (S["y"], ow)], stim, exp)
        orange = f"{ow-1}:0" if op == "extract_u" else "W-1:0"
        ports = port_lines([("input", "clk, rst_n", 1, ""), ("input", S["iv"], 1, "input is valid this cycle"),
                            ("input", S["d"], "W-1:0", "input word"), ("output", S["ov"], 1, "result is valid"),
                            ("output", S["y"], orange, "result")])
        if op == "extract_u":
            purpose = "Design a pipelined bit-field extractor."
            spec = [f"{S['y']} = {S['d']}[{lsb+wd-1}:{lsb}], the {wd}-bit field whose least significant bit is bit {lsb}, zero-extended as an unsigned value."]
        elif op == "extract_s":
            purpose = "Design a pipelined signed bit-field extractor with sign extension."
            spec = [f"Take the {wd}-bit field {S['d']}[{lsb+wd-1}:{lsb}] and interpret it as a signed two's-complement number.",
                    f"{S['y']} is that value sign-extended to W bits (bit {lsb+wd-1} of the input is the sign bit)."]
        elif op == "byte_swap":
            purpose = "Design a pipelined byte-order swapper (endianness converter)."
            spec = [f"W is a multiple of 8. {S['y']} contains the {W//8} bytes of {S['d']} in reverse order:",
                    f"input byte 0 ({S['d']}[7:0]) becomes the most significant byte of {S['y']}, and so on. Bits inside a byte keep their order."]
        else:
            purpose = "Design a pipelined bit-order reverser."
            spec = [f"{S['y']}[i] = {S['d']}[W-1-i] for every bit position i from 0 to W-1."]
        timing = timing_block(variant, L, S["ov"], "input word", when_text(L, "the input"), f"{S['y']} is correct")
        desc = make_description(purpose, "field_ops", [("W", W, "input width in bits")], ports, spec, timing)
        mut = {"lat+1": self.emit(p, extra=1), "func": self.emit(p, bug="func"), "noreset": self.emit(p, bug="noreset")}
        if L >= 2:
            mut["lat-1"] = self.emit(p, Lover=L - 1)
        return Problem(self.name, p, "field_ops", desc, self.emit(p), tb, mut, L, self.signature(p))


# ===================================================================== H: find_first_set
class FindFirstSet:
    name = "find_first_set"

    def sample_params(self, rng):
        return dict(N=rng.choice([4, 6, 8, 12, 16, 24, 32]), hi=rng.randrange(2), L=rng.randint(1, 3), style=rng.randrange(3))

    def signature(self, p):
        return (p["N"], p["hi"], p["L"])

    def emit(self, p, extra=0, bug=None, Lover=None):
        S = STYLES1[p["style"]]
        L = (Lover or p["L"]) + extra
        N = p["N"]
        iw = max(1, clog2(N))
        hi = p["hi"] ^ (1 if bug == "func" else 0)
        rng_loop = "for (k = 0; k < N; k = k + 1)" if hi else "for (k = N-1; k >= 0; k = k - 1)"
        lines = [f"module find_first_set #(parameter N = {N}) (", "    input clk,", "    input rst_n,", f"    input {S['iv']},",
                 f"    input [N-1:0] {S['d']},", f"    output {S['ov']},", f"    output found,", f"    output [{iw-1}:0] idx", ");",
                 f"  reg [{iw-1}:0] i_c;", "  reg f_c;", "  integer k;", "  always @* begin", "    i_c = 0;", "    f_c = 1'b0;",
                 f"    {rng_loop}", f"      if ({S['d']}[k]) begin i_c = k; f_c = 1'b1; end", "  end"]
        lines += pipe_tail(L, S["iv"], [("f", 1, "f_c"), ("i", iw, "i_c")], S["ov"], [("found", "f"), ("idx", "i")],
                           noreset=(bug == "noreset"))
        lines.append("endmodule")
        return "\n".join(lines) + "\n"

    def build(self, p, rng, variant):
        S = STYLES1[p["style"]]
        N, hi, L = p["N"], p["hi"], p["L"]
        iw = max(1, clog2(N))

        def f(s):
            x = s[S["d"]]
            if x == 0:
                return {"found": 0, "idx": 0}
            return {"found": 1, "idx": (x.bit_length() - 1) if hi else ((x & -x).bit_length() - 1)}
        stim, rst = base_stim(rng, 240, {S["d"]: N})
        for s in stim:
            s[S["iv"]] = s.pop("_iv")
            r = rng.random()
            if r < 0.15:
                s[S["d"]] = 0
            elif r < 0.55:
                s[S["d"]] = 1 << rng.randrange(N)
            elif r < 0.75:
                s[S["d"]] = (rng.getrandbits(N)) & (mask(N) << rng.randrange(N))
                s[S["d"]] &= mask(N)
        exp = pipe_model(stim, L, f, ["found", "idx"], S["ov"], S["iv"])
        tb = make_tb("find_first_set", [(S["iv"], 1), (S["d"], N)], [(S["ov"], 1), ("found", 1), ("idx", iw)], stim, exp)
        ports = port_lines([("input", "clk, rst_n", 1, ""), ("input", S["iv"], 1, "input is valid this cycle"),
                            ("input", S["d"], "N-1:0", "request vector"), ("output", S["ov"], 1, "outputs are valid"),
                            ("output", "found", 1, "at least one bit of the request vector was set"),
                            ("output", "idx", f"{iw-1}:0", "index of the selected bit")])
        which = "highest-numbered" if hi else "lowest-numbered"
        spec = [f"Select the {which} set bit of {S['d']} (bit 0 is the least significant bit).",
                f"found = 1 if {S['d']} is non-zero, otherwise 0. idx is the index of the selected bit; if {S['d']} is zero, idx = 0."]
        timing = timing_block(variant, L, S["ov"], "request vector", when_text(L, "the request"), "found and idx are correct")
        desc = make_description("Design a pipelined priority encoder.", "find_first_set", [("N", N, "request vector width")], ports, spec, timing)
        mut = {"lat+1": self.emit(p, extra=1), "func": self.emit(p, bug="func"), "noreset": self.emit(p, bug="noreset")}
        if L >= 2:
            mut["lat-1"] = self.emit(p, Lover=L - 1)
        return Problem(self.name, p, "find_first_set", desc, self.emit(p), tb, mut, L, self.signature(p))


# ===================================================================== G: seq_gap
class SeqGap:
    name = "seq_gap"

    def sample_params(self, rng):
        return dict(W=rng.choice([8, 12, 16, 24, 32]), L=rng.choice([1, 2]), style=rng.randrange(3))

    def signature(self, p):
        return (p["W"], p["L"])

    def emit(self, p, extra=0, bug=None, Lover=None):
        S = STYLES1[p["style"]]
        L = (Lover or p["L"]) + extra
        W = p["W"]
        sq = S["d"]
        nxt = "e_r + 1'b1" if bug == "resync" else f"{sq} + 1'b1"
        have_cmp = "1'b1" if bug == "first" else "h_r"
        rst_lines = [] if bug == "noreset" else None
        lines = [f"module seq_gap #(parameter W = {W}) (", "    input clk,", "    input rst_n,", f"    input {S['iv']},",
                 f"    input [W-1:0] {sq},", f"    output {S['ov']},", "    output gap,", "    output [W-1:0] missing", ");",
                 "  reg [W-1:0] e_r;", "  reg h_r;",
                 f"  wire [W-1:0] diff = {sq} - e_r;",
                 f"  wire gap_c = {have_cmp} && ({sq} != e_r);",
                 f"  wire [W-1:0] miss_c = {have_cmp} ? diff : {{W{{1'b0}}}};",
                 "  always @(posedge clk) begin"]
        if bug == "noreset":
            lines += [f"    if ({S['iv']}) begin e_r <= {nxt}; h_r <= 1'b1; end"]
        else:
            lines += ["    if (!rst_n) begin e_r <= {W{1'b0}}; h_r <= 1'b0; end",
                      f"    else if ({S['iv']}) begin e_r <= {nxt}; h_r <= 1'b1; end"]
        lines.append("  end")
        lines += pipe_tail(L, S["iv"], [("g", 1, "gap_c"), ("m", W, "miss_c")], S["ov"], [("gap", "g"), ("missing", "m")],
                           noreset=(bug == "noreset"))
        lines.append("endmodule")
        return "\n".join(lines) + "\n"

    def build(self, p, rng, variant):
        S = STYLES1[p["style"]]
        W, L = p["W"], p["L"]
        m = mask(W)
        T = 260
        stim, rst = base_stim(rng, T, {S["d"]: W}, 0.7)
        e = None
        prev = rng.getrandbits(W)
        res = {}
        for t, s in enumerate(stim):
            s[S["iv"]] = s.pop("_iv")
            if not s["rst_n"]:
                e = None
                prev = rng.getrandbits(W)
                continue
            if s[S["iv"]]:
                r = rng.random()
                if r < 0.6:
                    v = (prev + 1) & m
                elif r < 0.75:
                    v = (prev + 1 + rng.randint(1, 5)) & m
                elif r < 0.85:
                    v = (prev - rng.randint(0, 4)) & m
                elif r < 0.9:
                    v = m if e is None else (e - 1) & m
                else:
                    v = rng.getrandbits(W)
                s[S["d"]] = v
                prev = v
                if e is None:
                    res[t] = {"gap": 0, "missing": 0}
                else:
                    res[t] = {"gap": int(v != e), "missing": (v - e) & m}
                e = (v + 1) & m
        # wrap-around coverage: force a run through 2^W - 1 -> 0 after the first reset phase
        for t, s in enumerate(stim):
            s["_t"] = t
        f = lambda s: res[s["_t"]]
        exp = pipe_model(stim, L, f, ["gap", "missing"], S["ov"], S["iv"])
        tb = make_tb("seq_gap", [(S["iv"], 1), (S["d"], W)], [(S["ov"], 1), ("gap", 1), ("missing", W)], stim, exp)
        ports = port_lines([("input", "clk, rst_n", 1, ""), ("input", S["iv"], 1, "a sequence number arrives this cycle"),
                            ("input", S["d"], "W-1:0", "sequence number"), ("output", S["ov"], 1, "gap and missing are valid"),
                            ("output", "gap", 1, "this sequence number was not the expected one"),
                            ("output", "missing", "W-1:0", "distance from the expected number")])
        sq = S["d"]
        spec = [f"The design tracks the next expected sequence number. Sequence numbers are W-bit values that wrap around modulo 2^W.",
                f"After reset no number is expected yet: the first accepted {sq} is never a gap (gap = 0, missing = 0).",
                f"For every later accepted {sq}: gap = 1 if {sq} differs from the expected number, otherwise 0;",
                f"missing = ({sq} - expected) mod 2^W when valid (it is 0 when there is no gap).",
                f"After every accepted {sq} the expected number becomes ({sq} + 1) mod 2^W, so the tracker resynchronises on the number it just saw.",
                f"Cycles with {S['iv']} = 0 change nothing. Reset discards the expected number."]
        timing = timing_block(variant, L, S["ov"], "sequence number", when_text(L, "the sequence number"), "gap and missing are correct")
        desc = make_description("Design a sequence-number gap detector for a numbered message stream.", "seq_gap",
                                [("W", W, "sequence number width")], ports, spec, timing)
        mut = {"lat+1": self.emit(p, extra=1), "resync": self.emit(p, bug="resync"), "first": self.emit(p, bug="first"),
               "noreset": self.emit(p, bug="noreset")}
        if L >= 2:
            mut["lat-1"] = self.emit(p, Lover=L - 1)
        return Problem(self.name, p, "seq_gap", desc, self.emit(p), tb, mut, L, self.signature(p))


# ===================================================================== F: stream_frame_hdr
FNAMES = ["kind", "seq", "len", "flags", "ident", "stamp", "port", "ver", "chan", "tag"]


class StreamFrameHdr:
    name = "stream_frame_hdr"

    def sample_params(self, rng):
        N = rng.randint(3, 9)
        cuts = []
        left = N
        while left > 0:
            w = min(left, rng.randint(1, 4))
            cuts.append(w)
            left -= w
        names = rng.sample(FNAMES, len(cuts))
        return dict(N=N, widths=cuts, names=names, be=rng.randrange(2), L=rng.choice([1, 1, 2]))

    def signature(self, p):
        return (p["N"], tuple(p["widths"]), p["be"], p["L"])

    def layout(self, p):
        off = 0
        out = []
        for n, w in zip(p["names"], p["widths"]):
            out.append((n, off, w))
            off += w
        return out

    def emit(self, p, extra=0, bug=None, Lover=None):
        L = (Lover or p["L"]) + extra
        N = p["N"]
        iw = clog2(N + 1)
        be = p["be"] ^ (1 if bug == "func" else 0)
        lay = self.layout(p)
        lines = [f"module frame_hdr (", "    input clk,", "    input rst_n,", "    input in_valid,", "    input in_last,",
                 "    input [7:0] in_data,", "    output hdr_valid" + ("," if lay else "")]
        for i, (n, o, w) in enumerate(lay):
            lines.append(f"    output [{8*w-1}:0] {n}" + ("," if i < len(lay) - 1 else ""))
        lines.append(");")
        lines.append(f"  localparam N = {N};")
        lines.append(f"  reg [{iw-1}:0] idx;")
        for k in range(N - 1):
            lines.append(f"  reg [7:0] b{k}_r;")
        for k in range(N - 1):
            lines.append(f"  wire [7:0] b{k} = (idx == {k}) ? in_data : b{k}_r;")
        lines.append(f"  wire [7:0] b{N-1} = in_data;")
        lines.append(f"  wire acc = in_valid && (idx == {N-1});")
        clr = "in_last" if bug != "nolast" else "1'b0"
        lines.append("  always @(posedge clk) begin")
        if bug != "noreset":
            lines.append(f"    if (!rst_n) idx <= {iw}'d0;\n    else if (in_valid) begin")
        else:
            lines.append("    if (in_valid) begin")
        lines.append(f"      if ({clr}) idx <= {iw}'d0;")
        lines.append(f"      else if (idx < N) idx <= idx + {iw}'d1;")
        lines.append("    end")
        lines.append("  end")
        lines.append("  always @(posedge clk) begin")
        for k in range(N - 1):
            lines.append(f"    if (in_valid && idx == {k}) b{k}_r <= in_data;")
        lines.append("  end")
        stage1 = []
        for n, o, w in lay:
            bs = [f"b{o+j}" for j in range(w)]
            if not be:
                bs = bs[::-1]
            stage1.append((n, 8 * w, "{" + ", ".join(bs) + "}"))
        lines += pipe_tail(L, "acc", stage1, "hdr_valid", [(n, n) for n, _, _ in stage1], noreset=(bug == "noreset"))
        lines.append("endmodule")
        return "\n".join(lines) + "\n"

    def build(self, p, rng, variant):
        N, L, be = p["N"], p["L"], p["be"]
        lay = self.layout(p)
        T = 320
        rst, mids = reset_pattern(rng, T, 3)
        stim = []
        idx = 0
        left_in_frame = rng.randint(1, N + 4)
        res = {}
        for t in range(T):
            iv = int(rng.random() < 0.75)
            if t < 2:
                iv = 0
            last = 0
            d = rng.getrandbits(8)
            if rst[t] == 0:
                idx = 0
                left_in_frame = rng.randint(1, N + 4)
                if t >= 2:
                    iv = 1
                    last = int(rng.random() < 0.3)
                stim.append({"rst_n": 0, "in_valid": iv, "in_last": last, "in_data": d, "_t": t})
                continue
            if iv:
                left_in_frame -= 1
                last = int(left_in_frame == 0)
            stim.append({"rst_n": 1, "in_valid": iv, "in_last": last, "in_data": d, "_t": t, "_idx": idx})
            if iv:
                stim[t]["_b"] = d
        # second pass: state machine on accepted bytes
        buf = []
        idx = 0
        for t, s in enumerate(stim):
            if not s["rst_n"]:
                idx, buf = 0, []
                s["_p"] = 0
                continue
            s["_p"] = 0
            if s["in_valid"]:
                if idx < N:
                    buf = buf[:idx] + [s["in_data"]]
                if idx == N - 1:
                    s["_p"] = 1
                    flds = {}
                    for n, o, w in lay:
                        bs = buf[o:o + w]
                        if not be:
                            bs = bs[::-1]
                        v = 0
                        for b in bs:
                            v = (v << 8) | b
                        flds[n] = v
                    res[t] = flds
                if s["in_last"]:
                    idx, buf = 0, []
                elif idx < N:
                    idx += 1
        f = lambda s: res[s["_t"]]
        exp = pipe_model(stim, L, f, [n for n, _, _ in lay], "hdr_valid", "_p")
        outs = [("hdr_valid", 1)] + [(n, 8 * w) for n, _, w in lay]
        tb = make_tb("frame_hdr", [("in_valid", 1), ("in_last", 1), ("in_data", 8)], outs, stim, exp)
        rows = [("input", "clk, rst_n", 1, ""), ("input", "in_valid", 1, "in_data carries a byte this cycle"),
                ("input", "in_last", 1, "this byte is the last byte of its frame (only with in_valid)"),
                ("input", "in_data", "7:0", "one byte per valid cycle"),
                ("output", "hdr_valid", 1, "all header fields are valid")]
        for n, o, w in lay:
            rows.append(("output", n, f"{8*w-1}:0", f"header bytes {o}" + (f"-{o+w-1}" if w > 1 else "")))
        ports = port_lines(rows)
        order = "big-endian (first byte received is the most significant byte)" if be else "little-endian (first byte received is the least significant byte)"
        spec = [f"A frame is a sequence of bytes accepted on cycles with in_valid = 1; the byte accepted together with in_last = 1 ends the frame.",
                "After reset the next accepted byte is the first byte of a frame, and so is the next accepted byte after the end of a frame.",
                "Idle cycles (in_valid = 0) may occur anywhere, including inside a frame, and are ignored; in_data is arbitrary then.",
                f"The header is the first {N} bytes of a frame. Header byte 0 is the first accepted byte of the frame. Fields, all {order}:"]
        for n, o, w in lay:
            spec.append(f"    {n}: header byte{'s' if w > 1 else ''} {o}" + (f"-{o+w-1}" if w > 1 else "") + f" ({8*w} bit{'s' if w > 1 else ''})")
        spec += [f"hdr_valid pulses once per frame that has at least {N} bytes, triggered by the {N}th accepted byte of the frame.",
                 f"Frames shorter than {N} bytes produce no pulse. Bytes after the {N}th byte are ignored until the frame ends."]
        timing = timing_block(variant, L, "hdr_valid", "last header byte", when_text(L, f"header byte {N-1}"),
                              "all header fields are correct")
        desc = make_description("Design a streaming frame-header extractor for a byte-serial interface.", "frame_hdr", [], ports, spec, timing)
        mut = {"lat+1": self.emit(p, extra=1), "func": self.emit(p, bug="func"), "nolast": self.emit(p, bug="nolast"),
               "noreset": self.emit(p, bug="noreset")}
        if L >= 2:
            mut["lat-1"] = self.emit(p, Lover=L - 1)
        return Problem(self.name, p, "frame_hdr", desc, self.emit(p), tb, mut, L, self.signature(p))
