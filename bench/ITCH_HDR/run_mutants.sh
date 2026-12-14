#!/usr/bin/env bash
# Sanity-check the ITCH_HDR testbench: the golden design must pass, and each
# deliberately broken design ("mutant") must fail in the expected way.
# Usage: bash run_mutants.sh        (run inside bench/ITCH_HDR, needs iverilog)
set -u
cd "$(dirname "$0")"
W=$(mktemp -d)
CORE() { sed 's/module itch_hdr_dec/module core/' golden.v; }

# wrapper that adds one register stage on all outputs (latency 2)
CORE > "$W/m_latency2.v"; cat >> "$W/m_latency2.v" <<'EOF'
module itch_hdr_dec(input clk, rst_n, in_valid, in_sop, input [7:0] in_data,
  output reg hdr_valid, output reg [7:0] msg_type, output reg [15:0] stock_locate,
  output reg [15:0] tracking_num, output reg [47:0] timestamp);
  wire v; wire [7:0] t; wire [15:0] l,k; wire [47:0] s;
  core c(clk,rst_n,in_valid,in_sop,in_data,v,t,l,k,s);
  always @(posedge clk) begin
    if (!rst_n) hdr_valid <= 0; else hdr_valid <= v;
    msg_type <= t; stock_locate <= l; tracking_num <= k; timestamp <= s;
  end
endmodule
EOF

# hdr_valid held for two cycles
CORE > "$W/m_wide_pulse.v"; cat >> "$W/m_wide_pulse.v" <<'EOF'
module itch_hdr_dec(input clk, rst_n, in_valid, in_sop, input [7:0] in_data,
  output hdr_valid, output [7:0] msg_type, output [15:0] stock_locate,
  output [15:0] tracking_num, output [47:0] timestamp);
  wire v; reg q;
  core c(clk,rst_n,in_valid,in_sop,in_data,v,msg_type,stock_locate,tracking_num,timestamp);
  always @(posedge clk) q <= rst_n & v;
  assign hdr_valid = v | q;
endmodule
EOF

# timestamp assembled little-endian (functional bug, latency still 1)
sed -e "s/timestamp\[47:40\]   <= in_data/timestamp[7:0]     <= in_data/" \
    -e "s/timestamp\[39:32\]   <= in_data/timestamp[15:8]    <= in_data/" \
    -e "s/timestamp\[31:24\]   <= in_data/timestamp[23:16]   <= in_data/" \
    -e "s/timestamp\[23:16\]   <= in_data/timestamp[31:24]   <= in_data/" \
    -e "s/timestamp\[15:8\]    <= in_data/timestamp[39:32]   <= in_data/" \
    -e "s/timestamp\[7:0\] <= in_data/timestamp[47:40] <= in_data/" \
    golden.v > "$W/m_timestamp_le.v"

# stock_locate bytes swapped
sed -e "s/stock_locate\[15:8\] <= in_data/stock_locate[7:0]  <= in_data/" \
    -e "s/stock_locate\[7:0\]  <= in_data/stock_locate[15:8] <= in_data/" \
    golden.v > "$W/m_locate_swap.v"

# reset does not clear the partial-header state
grep -v -e "nxt          <= 4'd0;" -e "active       <= 1'b0;" golden.v > "$W/m_reset_keeps_state.v"
# note: the grep above also removes the reset-branch lines only (they have this exact spacing)

# cannot start a new message on the cycle right after hdr_valid (II = 2)
sed "s/if (in_valid \&\& in_sop) begin/if (in_valid \&\& in_sop \&\& !hdr_valid) begin/" \
    golden.v > "$W/m_no_back_to_back.v"

# combinational outputs: hdr_valid appears one cycle early (latency 0)
cat > "$W/m_latency0.v" <<'EOF'
module itch_hdr_dec(input clk, rst_n, in_valid, in_sop, input [7:0] in_data,
  output hdr_valid, output [7:0] msg_type, output [15:0] stock_locate,
  output [15:0] tracking_num, output [47:0] timestamp);
  reg [3:0] nxt; reg active; reg [7:0] t; reg [15:0] l, k; reg [47:0] s;
  always @(posedge clk) begin
    if (!rst_n) begin nxt <= 0; active <= 0; end
    else if (in_valid && in_sop) begin t <= in_data; nxt <= 1; active <= 1; end
    else if (in_valid && active) begin
      nxt <= nxt + 1;
      case (nxt)
        1: l[15:8] <= in_data;  2: l[7:0] <= in_data;
        3: k[15:8] <= in_data;  4: k[7:0] <= in_data;
        5: s[47:40] <= in_data; 6: s[39:32] <= in_data; 7: s[31:24] <= in_data;
        8: s[23:16] <= in_data; 9: s[15:8] <= in_data;  10: active <= 0;
        default: ;
      endcase
    end
  end
  assign hdr_valid = rst_n && in_valid && !in_sop && active && nxt == 4'd10;
  assign msg_type = t; assign stock_locate = l; assign tracking_num = k;
  assign timestamp = {s[47:8], in_data};
endmodule
EOF

printf "%-24s %-11s %-18s %s\n" design FUNC LATENCY ALL_TESTS_PASSED
run() {
  out=$(iverilog -g2012 -o "$W/sim.vvp" "$1" testbench.v 2>&1 && vvp "$W/sim.vvp" 2>&1)
  f=$(echo "$out" | grep -o -m1 "FUNC [A-Z]*" | awk '{print $2}')
  l=$(echo "$out" | grep -o -m1 "LATENCY [A-Z]*" | awk '{print $2}')
  a=no; echo "$out" | grep -q "ALL TESTS PASSED" && a=yes
  printf "%-24s %-11s %-18s %s\n" "$2" "${f:-?}" "${l:-?}" "$a"
}
run golden.v golden
for m in "$W"/m_*.v; do run "$m" "$(basename "$m" .v)"; done
rm -rf "$W"
