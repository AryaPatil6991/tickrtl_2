module itch_bbo (
    input clk,
    input rst_n,
    input ev_valid,
    input ev_is_buy,
    input [31:0] ev_price,
    output bbo_valid,
    output bid_vld,
    output [31:0] bid_px,
    output ask_vld,
    output [31:0] ask_px
);
  reg bv, av;
  reg [31:0] bp, ap;
  wire [31:0] nap = ev_is_buy ? ap : ((!av || ev_price < ap) ? ev_price : ap);
  wire [31:0] nbp = ev_is_buy ? ((!bv || (ev_price > bp)) ? ev_price : bp) : bp;
  wire nbv = bv | ev_is_buy;
  wire nav = av | ~ev_is_buy;
  always @(posedge clk) begin
    if (!rst_n) begin bv <= 1'b0; av <= 1'b0; bp <= 32'd0; ap <= 32'd0; end
    else if (ev_valid) begin bv <= nbv; av <= nav; bp <= nbp; ap <= nap; end
  end
  reg v_1;
  reg bv_o_1;
  reg av_o_1;
  reg [31:0] bp_o_1;
  reg [31:0] ap_o_1;
  reg v_2;
  reg bv_o_2;
  reg av_o_2;
  reg [31:0] bp_o_2;
  reg [31:0] ap_o_2;
  always @(posedge clk) begin
    if (!rst_n) begin
      v_1 <= 1'b0;
      v_2 <= 1'b0;
    end else begin
      v_1 <= ev_valid;
      v_2 <= v_1;
    end
  end
  always @(posedge clk) begin
    bv_o_1 <= nbv;
    av_o_1 <= nav;
    bp_o_1 <= nbp;
    ap_o_1 <= nap;
    bv_o_2 <= bv_o_1;
    av_o_2 <= av_o_1;
    bp_o_2 <= bp_o_1;
    ap_o_2 <= ap_o_1;
  end
  assign bbo_valid = v_2;
  assign bid_vld = bv_o_2;
  assign ask_vld = av_o_2;
  assign bid_px = bp_o_2;
  assign ask_px = ap_o_2;
endmodule
