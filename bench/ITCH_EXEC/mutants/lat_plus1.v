module itch_exec_dec (
    input clk,
    input rst_n,
    input in_valid,
    input in_sop,
    input [7:0] in_data,
    output msg_valid,
    output [15:0] stock_locate,
    output [15:0] tracking_num,
    output [47:0] timestamp,
    output [63:0] order_ref,
    output [31:0] exec_shares,
    output [63:0] match_num
);
  reg [5:0] idx;
  reg active;
  reg [7:0] b0_r;
  reg [7:0] b1_r;
  reg [7:0] b2_r;
  reg [7:0] b3_r;
  reg [7:0] b4_r;
  reg [7:0] b5_r;
  reg [7:0] b6_r;
  reg [7:0] b7_r;
  reg [7:0] b8_r;
  reg [7:0] b9_r;
  reg [7:0] b10_r;
  reg [7:0] b11_r;
  reg [7:0] b12_r;
  reg [7:0] b13_r;
  reg [7:0] b14_r;
  reg [7:0] b15_r;
  reg [7:0] b16_r;
  reg [7:0] b17_r;
  reg [7:0] b18_r;
  reg [7:0] b19_r;
  reg [7:0] b20_r;
  reg [7:0] b21_r;
  reg [7:0] b22_r;
  reg [7:0] b23_r;
  reg [7:0] b24_r;
  reg [7:0] b25_r;
  reg [7:0] b26_r;
  reg [7:0] b27_r;
  reg [7:0] b28_r;
  reg [7:0] b29_r;
  wire [7:0] b1 = (idx == 1) ? in_data : b1_r;
  wire [7:0] b2 = (idx == 2) ? in_data : b2_r;
  wire [7:0] b3 = (idx == 3) ? in_data : b3_r;
  wire [7:0] b4 = (idx == 4) ? in_data : b4_r;
  wire [7:0] b5 = (idx == 5) ? in_data : b5_r;
  wire [7:0] b6 = (idx == 6) ? in_data : b6_r;
  wire [7:0] b7 = (idx == 7) ? in_data : b7_r;
  wire [7:0] b8 = (idx == 8) ? in_data : b8_r;
  wire [7:0] b9 = (idx == 9) ? in_data : b9_r;
  wire [7:0] b10 = (idx == 10) ? in_data : b10_r;
  wire [7:0] b11 = (idx == 11) ? in_data : b11_r;
  wire [7:0] b12 = (idx == 12) ? in_data : b12_r;
  wire [7:0] b13 = (idx == 13) ? in_data : b13_r;
  wire [7:0] b14 = (idx == 14) ? in_data : b14_r;
  wire [7:0] b15 = (idx == 15) ? in_data : b15_r;
  wire [7:0] b16 = (idx == 16) ? in_data : b16_r;
  wire [7:0] b17 = (idx == 17) ? in_data : b17_r;
  wire [7:0] b18 = (idx == 18) ? in_data : b18_r;
  wire [7:0] b19 = (idx == 19) ? in_data : b19_r;
  wire [7:0] b20 = (idx == 20) ? in_data : b20_r;
  wire [7:0] b21 = (idx == 21) ? in_data : b21_r;
  wire [7:0] b22 = (idx == 22) ? in_data : b22_r;
  wire [7:0] b23 = (idx == 23) ? in_data : b23_r;
  wire [7:0] b24 = (idx == 24) ? in_data : b24_r;
  wire [7:0] b25 = (idx == 25) ? in_data : b25_r;
  wire [7:0] b26 = (idx == 26) ? in_data : b26_r;
  wire [7:0] b27 = (idx == 27) ? in_data : b27_r;
  wire [7:0] b28 = (idx == 28) ? in_data : b28_r;
  wire [7:0] b29 = (idx == 29) ? in_data : b29_r;
  wire [7:0] b30 = in_data;
  wire [7:0] b0 = b0_r;
  wire acc = in_valid && !in_sop && active && (idx == 30);
  always @(posedge clk) begin
    if (!rst_n) begin idx <= 6'd0; active <= 1'b0; end
    else if (in_valid) begin
      if (in_sop) begin idx <= 6'd1; active <= (in_data == 8'h45); end
      else if (active) begin
        if (idx == 30) begin active <= 1'b0; idx <= 6'd0; end else idx <= idx + 6'd1;
      end
    end
  end
  always @(posedge clk) begin
    if (in_valid && in_sop) b0_r <= in_data;
    if (in_valid && !in_sop && active && idx == 1) b1_r <= in_data;
    if (in_valid && !in_sop && active && idx == 2) b2_r <= in_data;
    if (in_valid && !in_sop && active && idx == 3) b3_r <= in_data;
    if (in_valid && !in_sop && active && idx == 4) b4_r <= in_data;
    if (in_valid && !in_sop && active && idx == 5) b5_r <= in_data;
    if (in_valid && !in_sop && active && idx == 6) b6_r <= in_data;
    if (in_valid && !in_sop && active && idx == 7) b7_r <= in_data;
    if (in_valid && !in_sop && active && idx == 8) b8_r <= in_data;
    if (in_valid && !in_sop && active && idx == 9) b9_r <= in_data;
    if (in_valid && !in_sop && active && idx == 10) b10_r <= in_data;
    if (in_valid && !in_sop && active && idx == 11) b11_r <= in_data;
    if (in_valid && !in_sop && active && idx == 12) b12_r <= in_data;
    if (in_valid && !in_sop && active && idx == 13) b13_r <= in_data;
    if (in_valid && !in_sop && active && idx == 14) b14_r <= in_data;
    if (in_valid && !in_sop && active && idx == 15) b15_r <= in_data;
    if (in_valid && !in_sop && active && idx == 16) b16_r <= in_data;
    if (in_valid && !in_sop && active && idx == 17) b17_r <= in_data;
    if (in_valid && !in_sop && active && idx == 18) b18_r <= in_data;
    if (in_valid && !in_sop && active && idx == 19) b19_r <= in_data;
    if (in_valid && !in_sop && active && idx == 20) b20_r <= in_data;
    if (in_valid && !in_sop && active && idx == 21) b21_r <= in_data;
    if (in_valid && !in_sop && active && idx == 22) b22_r <= in_data;
    if (in_valid && !in_sop && active && idx == 23) b23_r <= in_data;
    if (in_valid && !in_sop && active && idx == 24) b24_r <= in_data;
    if (in_valid && !in_sop && active && idx == 25) b25_r <= in_data;
    if (in_valid && !in_sop && active && idx == 26) b26_r <= in_data;
    if (in_valid && !in_sop && active && idx == 27) b27_r <= in_data;
    if (in_valid && !in_sop && active && idx == 28) b28_r <= in_data;
    if (in_valid && !in_sop && active && idx == 29) b29_r <= in_data;
  end
  reg v_1;
  reg [15:0] stock_locate_1;
  reg [15:0] tracking_num_1;
  reg [47:0] timestamp_1;
  reg [63:0] order_ref_1;
  reg [31:0] exec_shares_1;
  reg [63:0] match_num_1;
  reg v_2;
  reg [15:0] stock_locate_2;
  reg [15:0] tracking_num_2;
  reg [47:0] timestamp_2;
  reg [63:0] order_ref_2;
  reg [31:0] exec_shares_2;
  reg [63:0] match_num_2;
  always @(posedge clk) begin
    if (!rst_n) begin
      v_1 <= 1'b0;
      v_2 <= 1'b0;
    end else begin
      v_1 <= acc;
      v_2 <= v_1;
    end
  end
  always @(posedge clk) begin
    stock_locate_1 <= {b1, b2};
    tracking_num_1 <= {b3, b4};
    timestamp_1 <= {b5, b6, b7, b8, b9, b10};
    order_ref_1 <= {b11, b12, b13, b14, b15, b16, b17, b18};
    exec_shares_1 <= {b19, b20, b21, b22};
    match_num_1 <= {b23, b24, b25, b26, b27, b28, b29, b30};
    stock_locate_2 <= stock_locate_1;
    tracking_num_2 <= tracking_num_1;
    timestamp_2 <= timestamp_1;
    order_ref_2 <= order_ref_1;
    exec_shares_2 <= exec_shares_1;
    match_num_2 <= match_num_1;
  end
  assign msg_valid = v_2;
  assign stock_locate = stock_locate_2;
  assign tracking_num = tracking_num_2;
  assign timestamp = timestamp_2;
  assign order_ref = order_ref_2;
  assign exec_shares = exec_shares_2;
  assign match_num = match_num_2;
endmodule
