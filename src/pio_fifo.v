module pio_fifo #(
    parameter integer LOG_DEPTH = 1
) (
    input wire clk, clear,
    input wire push, pop,
    input wire [15:0] write_data,
    output wire [15:0] head,
    output wire empty, full,
    output reg [LOG_DEPTH:0] level
);
    reg [15:0] words [0:(1 << LOG_DEPTH)-1];
    reg [LOG_DEPTH-1:0] rd_ptr, wr_ptr;
    assign head = words[rd_ptr];
    assign empty = level == 0;
    assign full = level[LOG_DEPTH];

    // The caller qualifies both requests against beginning-of-cycle level.
    // Clearing metadata makes every uninitialized payload unreachable.
    always @(posedge clk) begin
        if (!clear && push) words[wr_ptr] <= write_data;
        if (clear) begin
            rd_ptr <= 0;
            wr_ptr <= 0;
            level <= 0;
        end else begin
            if (push) wr_ptr <= wr_ptr + 1'b1;
            if (pop) rd_ptr <= rd_ptr + 1'b1;
            case ({push,pop})
                2'b10: level <= level + 1'b1;
                2'b01: level <= level - 1'b1;
                default: ;
            endcase
        end
    end
endmodule
