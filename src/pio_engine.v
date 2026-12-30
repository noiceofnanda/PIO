module pio_engine #(
    parameter integer ADDR_WIDTH = 6,
    parameter integer ENABLE_CRC = 1
) (
    input wire clk,
    input wire clear,
    input wire tick,
    input wire [15:0] instruction,
    input wire [15:0] pins,
    input wire [ADDR_WIDTH-1:0] wrap_bottom, wrap_top,
    input wire full_image,
    input wire [3:0] in_base, jmp_pin, out_base, set_base, side_base,
    input wire [15:0] out_mask, set_mask, side_mask,
    input wire out_unclaimed, set_unclaimed, side_unclaimed,
    input wire [7:0] watch_mask,
    output wire watched_low,
    input wire [2:0] side_count,
    input wire side_optional, side_pindir,
    input wire in_right, out_right, autopush, autopull,
    input wire [4:0] push_threshold, pull_threshold,
    input wire [15:0] reset_values,
    input wire [7:0] reset_dirs,
    input wire tx_empty, rx_full,
    input wire [15:0] tx_head,
    output wire tx_pop, rx_push, rx_drop,
    output reg [15:0] rx_word,
    output reg [ADDR_WIDTH-1:0] pc,
    output wire [ADDR_WIDTH-1:0] fetch_address,
    output wire fetch_update,
    output reg [15:0] pin_values,
    output reg [7:0] pin_dirs,
    output wire stalled, wait_stalled, delay_active,
    output wire illegal_fault, pin_fault, boundary_fault
);
    localparam [2:0] JMP=0, WAIT=1, IN=2, OUT=3, FIFO=4, MOV=5, SET=6, CRC=7;
    reg [15:0] x, y, isr, osr, crc_state, crc_poly;
    reg [15:0] crc_inverse;
    wire [15:0] crc_inverse_next;
    reg [4:0] isr_count, osr_count, delay_left;
    reg retry;

    function [15:0] reverse16;
        input [15:0] value;
        integer bit_index;
        begin
            for (bit_index=0; bit_index<16; bit_index=bit_index+1)
                reverse16[bit_index] = value[15-bit_index];
        end
    endfunction

    wire [2:0] op = instruction[15:13];
    wire [2:0] field = instruction[7:5];
    wire [4:0] operand = instruction[4:0];
    wire [4:0] count = operand[3:0] == 0 ? 5'd16 : {1'b0, operand[3:0]};
    wire [4:0] complement_count = 5'd16 - count;
    // Decode the encoded count directly (0 encodes 16), avoiding a
    // subtract-and-shift dependency in the mask path.
    wire [15:0] low_mask;
    genvar mask_index;
    generate
        for (mask_index=0; mask_index<16; mask_index=mask_index+1) begin : g_count_mask
            localparam [3:0] INDEX = mask_index;
            assign low_mask[mask_index] = operand[3:0] == 0 || operand[3:0] > INDEX;
        end
    endgenerate
    wire [15:0] input_bits = pins >> in_base;
    wire refill = autopull && osr_count >= pull_threshold;
    wire [15:0] out_source = refill ? tx_head : osr;
    wire [5:0] out_sum = {1'b0, count} + (refill ? 6'd0 : {1'b0, osr_count});
    wire [5:0] in_sum = {1'b0, count} + {1'b0, isr_count};
    wire auto_push_now = autopush && in_sum >= {1'b0, push_threshold};
    wire [15:0] extracted = (out_source >> (out_right ? 5'd0 : complement_count)) & low_mask;
    wire [15:0] out_shifted = out_right ? out_source >> count : out_source << count;

    reg [15:0] in_source, mov_source, crc_source;
    always @* begin
        case (field)
            0: in_source = input_bits;
            1: in_source = x;
            2: in_source = y;
            5: in_source = osr;
            default: in_source = 0;
        endcase
        case (operand[2:0])
            0: mov_source = input_bits;
            1: mov_source = x;
            2: mov_source = y;
            5: mov_source = isr;
            6: mov_source = osr;
            7: mov_source = ENABLE_CRC ? crc_state : 16'd0;
            default: mov_source = 0;
        endcase
        case (field)
            0: crc_source = input_bits;
            1: crc_source = x;
            2: crc_source = y;
            4: crc_source = isr;
            default: crc_source = 0;
        endcase
    end
    wire [15:0] in_bits = in_source & low_mask;
    wire [15:0] in_shifted = in_right ?
        ((isr >> count) | (in_bits << complement_count)) : ((isr << count) | in_bits);
    wire [15:0] moved = operand[4] ? reverse16(mov_source) :
                        operand[3] ? ~mov_source : mov_source;

    wire [2:0] delay_bits = 3'd5 - side_count - {2'b0, side_optional};
    wire [4:0] encoded_delay = instruction[12:8] & (5'h1f >> (3'd5-delay_bits));
    wire [4:0] side_bits = instruction[12:8] >> delay_bits;
    wire use_side = !retry && side_count != 0 && (!side_optional || instruction[12]);
    wire [15:0] side_value = {11'd0, side_bits} << side_base;

    reg legal, blocked, jump;
    always @* begin
        legal = 1;
        blocked = 0;
        jump = 0;
        case (op)
            JMP: begin
                case (field)
                    0: jump = 1;
                    1: jump = x == 0;
                    2: jump = x != 0;
                    3: jump = y == 0;
                    4: jump = y != 0;
                    5: jump = x != y;
                    6: jump = pins[jmp_pin];
                    7: jump = osr_count < pull_threshold;
                endcase
            end
            WAIT: begin
                legal = !instruction[6] && !instruction[5] && !operand[4];
                blocked = pins[operand[3:0]] != instruction[7];
            end
            IN: begin
                legal = !operand[4] && (field < 4 || field == 5);
                blocked = auto_push_now && rx_full;
            end
            OUT: begin
                legal = !operand[4] && field != 6;
                blocked = refill && tx_empty;
            end
            FIFO: begin
                legal = !instruction[6] && operand == 0;
                blocked = instruction[5] && (instruction[7] ? tx_empty : rx_full);
            end
            MOV: legal = operand[4:3] != 3 &&
                         (ENABLE_CRC || (operand[2:0] != 7 && field < 6));
            SET: legal = field < 3 || field == 4;
            CRC: legal = ENABLE_CRC && !operand[4] && field < 5;
        endcase
    end

    wire writes_out = (op == OUT && !blocked && (field == 0 || field == 4)) ||
                      (op == MOV && field == 0);
    wire writes_set = op == SET && (field == 0 || field == 4);
    wire [15:0] write_mask = (writes_out ? out_mask : 16'd0) |
                             (writes_set ? set_mask : 16'd0);
    wire [15:0] write_source = op == SET ? {11'd0, operand} :
                               op == OUT ? extracted : moved;
    wire [15:0] write_value = write_source << (op == SET ? set_base : out_base);
    wire issue = tick && !clear && !delay_active;
    assign illegal_fault = issue && !legal;
    assign pin_fault = issue && legal &&
        ((use_side && side_unclaimed) || (writes_out && out_unclaimed) ||
         (writes_set && set_unclaimed));
    wire attempt = issue && legal && !pin_fault;
    wire commit;
    wire [ADDR_WIDTH-1:0] next_pc;
    pio_pc_next #(.ADDR_WIDTH(ADDR_WIDTH)) pc_next (
        .pc(pc), .wrap_bottom(wrap_bottom), .wrap_top(wrap_top),
        .full_image(full_image), .retire(attempt && !blocked),
        .local_taken(jump), .local_target(operand),
        .computed_taken((op == MOV && field == 3) || (op == OUT && field == 5)),
        .computed_value(op == OUT ? extracted : moved),
        .next_pc(next_pc), .commit(commit), .boundary_fault(boundary_fault)
    );
    assign fetch_address = clear ? wrap_bottom : next_pc;
    assign fetch_update = clear || commit;
    assign delay_active = delay_left != 0;
    assign stalled = attempt && blocked;
    assign wait_stalled = stalled && op == WAIT;
    assign tx_pop = commit && ((op == OUT && refill) ||
                    (op == FIFO && instruction[7] && !tx_empty));
    wire explicit_push = op == FIFO && !instruction[7];
    assign rx_push = commit && ((op == IN && auto_push_now) || (explicit_push && !rx_full));
    assign rx_drop = commit && explicit_push && rx_full;

    always @* rx_word = op == IN ? in_shifted : isr;

    wire [15:0] side_lanes = use_side ? side_mask : 16'd0;
    wire [15:0] side_out = side_pindir ? 16'd0 : side_lanes;
    wire [7:0] side_dir = side_pindir ? side_lanes[15:8] : 8'd0;
    wire [15:0] op_out = commit && field == 0 ? write_mask : 16'd0;
    wire [7:0] op_dir = commit && field == 4 ? write_mask[15:8] : 8'd0;
    wire [15:0] pin_after_side = (pin_values & ~side_out) | (side_value & side_out);
    wire [7:0] dir_after_side = (pin_dirs & ~side_dir) | (side_value[15:8] & side_dir);

    assign watched_low = |(dir_after_side & ~pin_after_side[15:8] & watch_mask);

    wire [15:0] crc_result;
    generate
        if (ENABLE_CRC) begin : g_crc
            // Parallel reflected CRC for arbitrary runtime polynomial.
            // Q(z) = 1 + p[0]z + ... + p[14]z^15.
            // Q^-1 = Q * (Q^-1)^2 mod z^16 in GF(2).
            // Coefficients depend on indices at most i/2, so they have
            // logarithmic depth. Feedback is a truncated convolution.
            wire [15:0] inv, feedback;
            // Cache the inverse at the same retirement edge as MOV CRCPOLY.
            // This decouples coefficient generation from CRC STEP. The
            // next instruction sees the new polynomial and inverse together.
            assign crc_inverse_next = inv;
            wire [15:0] combined = crc_state ^ crc_source;
            assign inv[0] = 1'b1;
            genvar i, j;
            for (i=1; i<16; i=i+1) begin : g_inverse
                wire [(i/2):0] terms;
                for (j=0; j<=i/2; j=j+1) begin : g_term
                    if (i == 2*j) assign terms[j] = inv[j];
                    else assign terms[j] = inv[j] & moved[i-2*j-1];
                end
                assign inv[i] = ^terms;
            end
            for (i=0; i<16; i=i+1) begin : g_feedback
                wire [i:0] terms;
                for (j=0; j<=i; j=j+1) begin : g_term
                    assign terms[j] = combined[i-j] & crc_inverse[j];
                end
                assign feedback[i] = ^terms;
            end
            // Truncate feedback to the number of bits retired. Shift the
            // GF(2) convolution by that same count to obtain the new state.
            wire [15:0] active_feedback = feedback & low_mask;
            wire [31:0] product;
            assign product[0] = 1'b0;
            for (i=1; i<32; i=i+1) begin : g_product
                wire [15:0] terms;
                for (j=0; j<16; j=j+1) begin : g_term
                    if (i > j && i <= j+16)
                        assign terms[j] = active_feedback[j] & crc_poly[i-1-j];
                    else assign terms[j] = 1'b0;
                end
                assign product[i] = ^terms;
            end
            assign crc_result = ({16'd0, crc_state} ^ product) >> count;
        end else begin : g_no_crc
            assign crc_result = 0;
            assign crc_inverse_next = 1;
        end
    endgenerate

    // Only the architectural state advances on an engine tick. A stalled
    // instruction can write side-set on entry, but cannot pop or push a FIFO.
    always @(posedge clk) begin
        if (clear) begin
            pc <= wrap_bottom;
            x <= 0;
            y <= 0;
            isr <= 0;
            osr <= 0;
            isr_count <= 0;
            osr_count <= 16;
            crc_state <= 0;
            crc_poly <= 0;
            crc_inverse <= 1;
            delay_left <= 0;
            retry <= 0;
            pin_values <= reset_values;
            pin_dirs <= reset_dirs;
        end else if (tick) begin
            if (delay_active) delay_left <= delay_left - 1'b1;
            if (attempt && !boundary_fault) begin
                retry <= blocked;
                pin_values <= (pin_after_side & ~op_out) | (write_value & op_out);
                pin_dirs <= (dir_after_side & ~op_dir) | (write_value[15:8] & op_dir);
            end
            if (commit) begin
                pc <= next_pc;
                delay_left <= encoded_delay;
                case (op)
                    JMP: begin
                        if (field == 2) x <= x - 1'b1;
                        if (field == 4) y <= y - 1'b1;
                    end
                    IN: begin
                        isr <= auto_push_now ? 16'd0 : in_shifted;
                        isr_count <= auto_push_now ? 5'd0 : in_sum >= 16 ? 5'd16 : in_sum[4:0];
                    end
                    OUT: begin
                        osr <= out_shifted;
                        osr_count <= out_sum >= 16 ? 5'd16 : out_sum[4:0];
                        case (field)
                            1: x <= extracted;
                            2: y <= extracted;
                            7: begin isr <= extracted; isr_count <= count; end
                            default: ;
                        endcase
                    end
                    FIFO: begin
                        if (instruction[7]) begin
                            osr <= tx_empty ? x : tx_head;
                            osr_count <= 0;
                        end else begin
                            isr <= 0;
                            isr_count <= 0;
                        end
                    end
                    MOV: begin
                        case (field)
                            1: x <= moved;
                            2: y <= moved;
                            4: begin isr <= moved; isr_count <= 0; end
                            5: begin osr <= moved; osr_count <= 0; end
                            6: crc_state <= moved;
                            7: begin crc_poly <= moved; crc_inverse <= crc_inverse_next; end
                            default: ;
                        endcase
                    end
                    SET: begin
                        if (field == 1) x <= {11'd0, operand};
                        if (field == 2) y <= {11'd0, operand};
                    end
                    CRC: crc_state <= crc_result;
                    default: ;
                endcase
            end
        end
    end
endmodule


