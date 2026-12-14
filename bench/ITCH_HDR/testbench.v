`timescale 1ns/1ps
// Self-checking, cycle-accurate testbench for itch_hdr_dec (see design_description.txt).
// Conventions: inputs change 1 ns after a rising edge; outputs are observed 2 ns after it.
// Verdict lines: FUNC PASS/FAIL, LATENCY PASS/FAIL, and ALL TESTS PASSED only if both pass.
module tb_itch_hdr_dec;

    parameter EXPECT_L = 1;   // contracted latency in cycles (accept edge = edge 1)
    parameter TOL      = 4;   // extra cycles tolerated for the FUNC verdict only
    parameter MAXM     = 64;

    reg         clk, rst_n;
    reg         in_valid, in_sop;
    reg  [7:0]  in_data;
    wire        hdr_valid;
    wire [7:0]  msg_type;
    wire [15:0] stock_locate, tracking_num;
    wire [47:0] timestamp;

    itch_hdr_dec dut (
        .clk(clk), .rst_n(rst_n),
        .in_valid(in_valid), .in_sop(in_sop), .in_data(in_data),
        .hdr_valid(hdr_valid), .msg_type(msg_type),
        .stock_locate(stock_locate), .tracking_num(tracking_num),
        .timestamp(timestamp)
    );

    initial clk = 0;
    always #5 clk = ~clk;

    // ---------------- scoreboard / reference model ----------------
    integer cyc = 0;
    integer m_nxt = 0;
    reg     m_active = 0;
    reg     rst_s, seen_rst = 0, prev_valid = 0;
    reg  [7:0]  sh_type;
    reg  [15:0] sh_loc, sh_trk;
    reg  [47:0] sh_ts;
    integer n_acc = 0, n_seen = 0, lat, first_lat = -1;
    integer func_fail = 0, lat_fail = 0, pr_cnt = 0;

    reg  [7:0]  e_type [0:MAXM-1];
    reg  [15:0] e_loc  [0:MAXM-1];
    reg  [15:0] e_trk  [0:MAXM-1];
    reg  [47:0] e_ts   [0:MAXM-1];
    integer     e_cyc  [0:MAXM-1];

    always @(posedge clk) begin
        cyc   = cyc + 1;
        rst_s = rst_n;
        // ---- reference model: runs at the edge, sees the inputs the DUT samples ----
        if (!rst_s) begin
            m_active = 0; m_nxt = 0; seen_rst = 1;
        end else if (in_valid === 1'b1) begin
            if (in_sop === 1'b1) begin
                sh_type = in_data; m_nxt = 1; m_active = 1;
            end else if (m_active) begin
                case (m_nxt)
                    1:  sh_loc[15:8] = in_data;
                    2:  sh_loc[7:0]  = in_data;
                    3:  sh_trk[15:8] = in_data;
                    4:  sh_trk[7:0]  = in_data;
                    5:  sh_ts[47:40] = in_data;
                    6:  sh_ts[39:32] = in_data;
                    7:  sh_ts[31:24] = in_data;
                    8:  sh_ts[23:16] = in_data;
                    9:  sh_ts[15:8]  = in_data;
                    10: begin
                        sh_ts[7:0] = in_data;
                        e_type[n_acc] = sh_type; e_loc[n_acc] = sh_loc;
                        e_trk[n_acc]  = sh_trk;  e_ts[n_acc]  = sh_ts;
                        e_cyc[n_acc]  = cyc;
                        n_acc = n_acc + 1;
                        m_active = 0;
                    end
                endcase
                m_nxt = m_nxt + 1;
            end
        end
        // ---- observation 2 ns after the edge ----
        #2;
        if (seen_rst) begin
            if (!rst_s) begin
                if (hdr_valid !== 1'b0) begin
                    func_fail = 1;
                    if (pr_cnt < 6) begin pr_cnt = pr_cnt + 1; $display("FAIL cyc %0d: hdr_valid not 0 during reset", cyc); end
                end
            end else if (hdr_valid !== 1'b0 && hdr_valid !== 1'b1) begin
                func_fail = 1;
                if (pr_cnt < 6) begin pr_cnt = pr_cnt + 1; $display("FAIL cyc %0d: hdr_valid is X/Z", cyc); end
            end else if (hdr_valid === 1'b1) begin
                if (prev_valid) begin
                    func_fail = 1;
                    if (pr_cnt < 6) begin pr_cnt = pr_cnt + 1; $display("FAIL cyc %0d: hdr_valid wider than one cycle", cyc); end
                end
                if (n_seen >= n_acc) begin
                    // pulse with no completed header behind it: spurious or earlier than L=1
                    func_fail = 1; lat_fail = 1;
                    if (pr_cnt < 6) begin pr_cnt = pr_cnt + 1; $display("FAIL cyc %0d: unexpected or early hdr_valid", cyc); end
                end else begin
                    lat = cyc - e_cyc[n_seen] + 1;
                    if (first_lat < 0) first_lat = lat;
                    if (lat != EXPECT_L) begin
                        lat_fail = 1;
                        if (pr_cnt < 6) begin pr_cnt = pr_cnt + 1; $display("LAT msg %0d: latency %0d, expected %0d", n_seen, lat, EXPECT_L); end
                    end
                    if (lat > EXPECT_L + TOL) func_fail = 1;
                    if (msg_type !== e_type[n_seen] || stock_locate !== e_loc[n_seen] ||
                        tracking_num !== e_trk[n_seen] || timestamp !== e_ts[n_seen]) begin
                        func_fail = 1;
                        if (pr_cnt < 6) begin
                            pr_cnt = pr_cnt + 1;
                            $display("FAIL msg %0d: got t=%h l=%h k=%h ts=%h  exp t=%h l=%h k=%h ts=%h",
                                     n_seen, msg_type, stock_locate, tracking_num, timestamp,
                                     e_type[n_seen], e_loc[n_seen], e_trk[n_seen], e_ts[n_seen]);
                        end
                    end
                    n_seen = n_seen + 1;
                end
            end
        end
        prev_valid = (hdr_valid === 1'b1);
    end

    // ---------------- stimulus ----------------
    integer seed = 32'h1badf00d;
    integer k, j, npay;

    task send_byte(input sop, input [7:0] d);
        begin
            @(posedge clk); #1;
            in_valid = 1'b1; in_sop = sop; in_data = d;
        end
    endtask

    task idle(input integer n);
        integer i;
        begin
            for (i = 0; i < n; i = i + 1) begin
                @(posedge clk); #1;
                in_valid = 1'b0; in_sop = 1'b0; in_data = $random(seed);
            end
        end
    endtask

    task do_reset(input integer n);
        integer i;
        begin
            @(posedge clk); #1;
            rst_n = 1'b0; in_valid = 1'b0; in_sop = 1'b0; in_data = 8'h00;
            for (i = 0; i < n; i = i + 1) begin @(posedge clk); #1; end
            rst_n = 1'b1;
        end
    endtask

    task send_msg(input [7:0] ty, input [15:0] loc, input [15:0] trk,
                  input [47:0] ts, input integer npayload);
        integer i;
        begin
            send_byte(1'b1, ty);
            send_byte(1'b0, loc[15:8]); send_byte(1'b0, loc[7:0]);
            send_byte(1'b0, trk[15:8]); send_byte(1'b0, trk[7:0]);
            send_byte(1'b0, ts[47:40]); send_byte(1'b0, ts[39:32]);
            send_byte(1'b0, ts[31:24]); send_byte(1'b0, ts[23:16]);
            send_byte(1'b0, ts[15:8]);  send_byte(1'b0, ts[7:0]);
            for (i = 0; i < npayload; i = i + 1) send_byte(1'b0, $random(seed));
        end
    endtask

    initial begin
        rst_n = 1'b0; in_valid = 1'b0; in_sop = 1'b0; in_data = 8'h00;
        do_reset(2);
        idle(2);
        // directed message: catches byte-order mistakes
        send_msg(8'h41, 16'h1234, 16'hABCD, 48'h0123456789AB, 3);
        idle(2);
        // back-to-back messages with no payload and no gap (II = 1)
        send_msg(8'hFF, 16'hFFFF, 16'hFFFF, 48'hFFFFFFFFFFFF, 0);
        send_msg(8'h00, 16'h0000, 16'h0000, 48'h000000000000, 0);
        send_msg(8'h58, 16'h00FF, 16'hFF00, 48'h0000FFFF0000, 0);
        idle(3);
        // reset in the middle of a header; the stray bytes that follow must be ignored
        send_byte(1'b1, 8'h55); send_byte(1'b0, 8'h11); send_byte(1'b0, 8'h22);
        send_byte(1'b0, 8'h33); send_byte(1'b0, 8'h44);
        do_reset(1);
        for (j = 0; j < 7; j = j + 1) send_byte(1'b0, 8'hA0 + j);   // no header in progress
        idle(2);
        send_msg(8'h44, 16'h4321, 16'h8765, 48'hA1B2C3D4E5F6, 2);
        idle(2);
        // random messages with random payload length and gaps
        for (k = 0; k < 16; k = k + 1) begin
            npay = $random(seed) & 7;
            send_msg($random(seed), $random(seed), $random(seed),
                     {$random(seed), $random(seed)}, npay);
            idle($random(seed) & 3);
        end
        idle(12);
        if (n_seen != n_acc) begin
            func_fail = 1;
            $display("FAIL: %0d headers accepted but only %0d outputs seen", n_acc, n_seen);
        end
        if (n_acc == 0) func_fail = 1;
        if (func_fail == 0) $display("FUNC PASS");    else $display("FUNC FAIL");
        if (lat_fail  == 0) $display("LATENCY PASS (L=%0d)", EXPECT_L);
        else                $display("LATENCY FAIL (expected L=%0d, first message L=%0d)", EXPECT_L, first_lat);
        $display("INFO messages=%0d outputs=%0d", n_acc, n_seen);
        if (func_fail == 0 && lat_fail == 0) $display("ALL TESTS PASSED");
        $finish;
    end

    initial begin
        #500000;
        $display("TIMEOUT");
        $finish;
    end
endmodule
