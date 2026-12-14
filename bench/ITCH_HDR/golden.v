// Golden reference: ITCH-inspired header decoder, latency L = 1, II = 1.
module itch_hdr_dec (
    input  wire        clk,
    input  wire        rst_n,
    input  wire        in_valid,
    input  wire        in_sop,
    input  wire [7:0]  in_data,
    output reg         hdr_valid,
    output reg  [7:0]  msg_type,
    output reg  [15:0] stock_locate,
    output reg  [15:0] tracking_num,
    output reg  [47:0] timestamp
);
    reg [3:0] nxt;      // index of the next expected header byte
    reg       active;   // inside a header

    always @(posedge clk) begin
        if (!rst_n) begin
            hdr_valid    <= 1'b0;
            msg_type     <= 8'h00;
            stock_locate <= 16'h0000;
            tracking_num <= 16'h0000;
            timestamp    <= 48'h0;
            nxt          <= 4'd0;
            active       <= 1'b0;
        end else begin
            hdr_valid <= 1'b0;
            if (in_valid && in_sop) begin
                msg_type <= in_data;
                nxt      <= 4'd1;
                active   <= 1'b1;
            end else if (in_valid && active) begin
                nxt <= nxt + 4'd1;
                case (nxt)
                    4'd1:  stock_locate[15:8] <= in_data;
                    4'd2:  stock_locate[7:0]  <= in_data;
                    4'd3:  tracking_num[15:8] <= in_data;
                    4'd4:  tracking_num[7:0]  <= in_data;
                    4'd5:  timestamp[47:40]   <= in_data;
                    4'd6:  timestamp[39:32]   <= in_data;
                    4'd7:  timestamp[31:24]   <= in_data;
                    4'd8:  timestamp[23:16]   <= in_data;
                    4'd9:  timestamp[15:8]    <= in_data;
                    4'd10: begin
                        timestamp[7:0] <= in_data;
                        hdr_valid      <= 1'b1;
                        active         <= 1'b0;
                    end
                    default: ;
                endcase
            end
        end
    end
endmodule
