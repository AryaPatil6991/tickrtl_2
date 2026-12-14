"""Vector-based, cycle-accurate self-checking testbench generator.

A testbench drives one input vector per clock edge and compares ALL outputs after every edge
against values computed by a Python reference model. Because the valid outputs are compared
on every cycle, a design with the wrong latency, a stuck or doubled pulse, or a missing
reset behaviour fails.

Timing: inputs change 1 ns after a rising edge; outputs are compared 2 ns after it.
exp[t] = outputs visible after edge t, given stim[0..t]. First two edges have rst_n = 0.
"""


def _mask(w):
    return (1 << w) - 1


def _decl(kind, name, w):
    return f"{kind} {name};" if w == 1 else f"{kind} [{w-1}:0] {name};"


def make_tb(module, in_ports, out_ports, stim, exp):
    """in_ports/out_ports: [(name, width)]. stim: list of dicts incl. 'rst_n'.
    exp: list of dicts name -> int or None (don't care)."""
    n = len(stim)
    assert len(exp) == n
    ib = 1 + sum(w for _, w in in_ports)
    ob = sum(w for _, w in out_ports)

    def pack_in(s):
        v = s["rst_n"] & 1
        for nm, w in in_ports:
            v = (v << w) | (s[nm] & _mask(w))
        return v

    def pack_out(e):
        v = m = 0
        for nm, w in out_ports:
            val = e.get(nm)
            v <<= w
            m <<= w
            if val is not None:
                v |= val & _mask(w)
                m |= _mask(w)
        return v, m

    L = []
    L.append("`timescale 1ns/1ps")
    L.append("module tb;")
    L.append(f"  localparam N = {n};")
    L.append(f"  localparam IN_BITS = {ib};")
    L.append(f"  localparam OUT_BITS = {ob};")
    L.append("  reg clk = 0;")
    L.append("  reg rst_n;")
    for nm, w in in_ports:
        L.append("  " + _decl("reg", nm, w))
    for nm, w in out_ports:
        L.append("  " + _decl("wire", nm, w))
    conns = [".clk(clk)", ".rst_n(rst_n)"] + [f".{nm}({nm})" for nm, _ in in_ports] \
        + [f".{nm}({nm})" for nm, _ in out_ports]
    L.append(f"  {module} dut ({', '.join(conns)});")
    L.append("  always #5 clk = ~clk;")
    L.append("  reg [IN_BITS-1:0]  stim_mem [0:N-1];")
    L.append("  reg [OUT_BITS-1:0] exp_mem  [0:N-1];")
    L.append("  reg [OUT_BITS-1:0] msk_mem  [0:N-1];")
    L.append("  wire [OUT_BITS-1:0] outs = {" + ", ".join(nm for nm, _ in out_ports) + "};")
    L.append("  integer t, errors;")
    L.append("  initial begin")
    for t in range(n):
        L.append(f"    stim_mem[{t}] = {ib}'h{pack_in(stim[t]):x};")
        ev, em = pack_out(exp[t])
        L.append(f"    exp_mem[{t}] = {ob}'h{ev:x}; msk_mem[{t}] = {ob}'h{em:x};")
    L.append("    errors = 0;")
    L.append("    {rst_n, " + ", ".join(nm for nm, _ in in_ports) + "} = stim_mem[0];")
    L.append("    for (t = 0; t < N; t = t + 1) begin")
    L.append("      @(posedge clk); #1;")
    L.append("      if (t + 1 < N) {rst_n, " + ", ".join(nm for nm, _ in in_ports) + "} = stim_mem[t+1];")
    L.append("      #1;")
    L.append("      if (((outs ^ exp_mem[t]) & msk_mem[t]) !== {OUT_BITS{1'b0}}) begin")
    L.append("        errors = errors + 1;")
    L.append('        if (errors <= 5) $display("FAIL cycle %0d: out=%h exp=%h mask=%h", t, outs, exp_mem[t], msk_mem[t]);')
    L.append("      end")
    L.append("    end")
    L.append('    if (errors == 0) $display("ALL TESTS PASSED"); else $display("FAILED: %0d mismatching cycles", errors);')
    L.append("    $finish;")
    L.append("  end")
    L.append('  initial begin #(N*10*2+1000); $display("TIMEOUT"); $finish; end')
    L.append("endmodule")
    return "\n".join(L) + "\n"
