module tt_um_pio_plus_v15 #(
    parameter integer ADDR_WIDTH = 6,
    parameter integer ENABLE_CRC = 1,
    parameter integer TX_LOG_DEPTH = 2,
    parameter integer WATCH_OPEN_DRAIN = 0,
    parameter integer DUAL = 1
) (
    input wire [7:0] ui_in,
    output wire [7:0] uo_out,
    input wire [7:0] uio_in,
    output wire [7:0] uio_out, uio_oe,
    input wire ena, clk, rst_n
);
    wire reset = !rst_n || !ena;
    wire finish, write_frame, valid_frame, miso;
    wire [6:0] addr, read_addr;
    wire [15:0] data;
    wire scrub0, scrub1, valid0, valid1;
    wire [15:0] data0, data1, excl0, excl1, od0, od1;
    wire [6:0] out0, out1;
    wire [7:0] val0, val1, oe0, oe1;
    reg selected;
    wire scrubbing = scrub0 || scrub1;
    wire select_frame = DUAL && addr == 7'h0b;
    wire select_read = DUAL && read_addr == 7'h0b;
    wire [15:0] read_data = select_read ? {15'd0,selected} :
                            selected ? data1 : data0;
    wire read_valid = select_read || (selected ? valid1 : valid0);
    always @(posedge clk)
        if (reset || scrubbing) selected <= 0;
        else if (finish && write_frame && select_frame && data <= 1)
            selected <= data[0];

    assign uo_out = {reset ? 1'b0 : miso, out0 | out1};
    assign uio_out = val0 | val1;
    assign uio_oe = oe0 | oe1;


    pio_mgmt_spi spi (
        .clk(clk), .reset(reset || scrubbing), .cs_n(ui_in[5]), .sclk(ui_in[6]), .mosi(ui_in[7]),
        .miso(miso), .begin_read(), .read_addr(read_addr), .read_data(read_data),
        .read_valid(read_valid), .finish(finish), .write_frame(write_frame),
        .valid_frame(valid_frame), .frame_addr(addr), .write_data(data)
    );

    pio_lane #(.ADDR_WIDTH(ADDR_WIDTH), .ENABLE_CRC(ENABLE_CRC),
        .TX_LOG_DEPTH(TX_LOG_DEPTH), .WATCH_OPEN_DRAIN(WATCH_OPEN_DRAIN)) lane0 (
        .clk(clk), .reset(reset), .ui_in(ui_in[4:0]), .uio_in(uio_in),
        .uo_out(out0), .uio_out(val0), .uio_oe(oe0), .scrubbing(scrub0),
        .finish(finish && selected == 1'b0 && !(select_frame && (!write_frame || data <= 1))),
        .addr(addr), .data(data), .write_frame(write_frame), .valid_frame(valid_frame),
        .read_addr(read_addr), .read_data(data0), .read_valid(valid0),
        .exclusive(excl0), .open_drain(od0), .peer_exclusive(excl1), .peer_drain(od1)
    );
    generate if (DUAL) begin : second
    pio_lane #(.ADDR_WIDTH(ADDR_WIDTH), .ENABLE_CRC(ENABLE_CRC),
        .TX_LOG_DEPTH(TX_LOG_DEPTH), .WATCH_OPEN_DRAIN(WATCH_OPEN_DRAIN)) lane1 (
        .clk(clk), .reset(reset), .ui_in(ui_in[4:0]), .uio_in(uio_in),
        .uo_out(out1), .uio_out(val1), .uio_oe(oe1), .scrubbing(scrub1),
        .finish(finish && selected == 1'b1 && !(select_frame && (!write_frame || data <= 1))),
        .addr(addr), .data(data), .write_frame(write_frame), .valid_frame(valid_frame),
        .read_addr(read_addr), .read_data(data1), .read_valid(valid1),
        .exclusive(excl1), .open_drain(od1), .peer_exclusive(excl0), .peer_drain(od0)
    );
    end else begin : single
        assign {scrub1,valid1,data1,excl1,od1,out1,val1,oe1} = 73'd0;
    end endgenerate
endmodule

module pio_lane #(
    parameter integer ADDR_WIDTH = 6,
    parameter integer ENABLE_CRC = 1,
    parameter integer TX_LOG_DEPTH = 2,
    parameter integer WATCH_OPEN_DRAIN = 0
) (
    input wire clk, reset, finish, write_frame, valid_frame,
    input wire [4:0] ui_in,
    input wire [7:0] uio_in,
    input wire [6:0] addr, read_addr,
    input wire [15:0] data, peer_exclusive, peer_drain,
    output wire [6:0] uo_out,
    output wire [7:0] uio_out, uio_oe,
    output reg scrubbing, read_valid,
    output reg [15:0] read_data, exclusive,
    output wire [15:0] open_drain
);
    wire pad_fault;
    localparam [6:0] CONTROL=0, STATUS=1, FAULT=2, IRQ=3, TX=4, RX=5, LEVEL=6, EVENTS=7;

    function [15:0] lane_mask;
        input [3:0] base;
        input [4:0] count;
        begin
            lane_mask = (16'hffff >> (5'd16 - count)) << base;
        end
    endfunction

    // Compact shadow/live fields. Pin masks and claim checks are computed
    // from the shadow only and captured on APPLY, off the execute path.
    reg [15:0] sh_div, sh_wait, sh_stall, divider, wait_limit, stall_limit;
    reg [11:0] sh_wrap;
    reg [6:0] sh_scope;
    reg [8:0] sh_side, sh_out, sh_set;
    reg [7:0] sh_in, inputs;
    reg [3:0] sh_shift, shifts;
    reg [9:0] sh_threshold, thresholds;
    reg [15:0] sh_exclusive, sh_drain;
    reg [15:0] sh_idle, sh_safe_oe, sh_safe_value, sh_reset_oe;
    reg [7:0] drain, idle, safe_oe, safe_value, reset_oe;
    assign open_drain = {drain,8'd0};
    reg [ADDR_WIDTH-1:0] wrap_bottom, wrap_top, idle_pc;
    reg full_image;
    reg [8:0] side;
    reg [3:0] out_base, set_base;
    reg [15:0] out_mask, set_mask, side_mask;
    reg out_unclaimed, set_unclaimed, side_unclaimed;

    wire [15:0] shadow_out_mask = lane_mask(sh_out[3:0], sh_out[8:4]);
    wire [15:0] shadow_set_mask = lane_mask(sh_set[3:0], sh_set[8:4]);
    wire [15:0] shadow_side_mask = lane_mask(sh_side[3:0], {2'b0, sh_side[6:4]});
    wire [15:0] shadow_claim = sh_exclusive | sh_drain;
    wire valid_apply =
        sh_wrap[5:0] <= sh_wrap[11:6] &&
        (sh_scope[6] ? ADDR_WIDTH == 6 :
         (sh_wrap[5] == sh_wrap[11] && sh_wrap[5] == sh_scope[5])) &&
        (ADDR_WIDTH == 6 || !sh_wrap[5]) &&
        ({2'b0,sh_side[3:0]} + {3'b0,sh_side[6:4]} <= 16) &&
        ({2'b0,sh_out[3:0]} + {1'b0,sh_out[8:4]} <= 16) &&
        ({2'b0,sh_set[3:0]} + {1'b0,sh_set[8:4]} <= 16) &&
        ({1'b0,sh_side[6:4]} + {3'b0,sh_side[7]} <= 5) &&
        sh_threshold[4:0] != 0 && sh_threshold[4:0] <= 16 &&
        sh_threshold[9:5] != 0 && sh_threshold[9:5] <= 16 &&
        !sh_exclusive[7] && sh_drain[7:0] == 0 &&
        (sh_exclusive & sh_drain) == 0 &&
        (sh_exclusive & (peer_exclusive | peer_drain)) == 0 &&
        (sh_drain & peer_exclusive) == 0 &&
        (sh_idle & ~(sh_exclusive & 16'h007f)) == 0 &&
        (sh_safe_oe & ~(sh_exclusive & 16'hff00)) == 0 &&
        (sh_safe_value & ~sh_safe_oe) == 0 &&
        (sh_reset_oe & ~(sh_exclusive & 16'hff00)) == 0;

    reg running, dirty, stop_pending, faulted, overrun, access_error;
    reg [5:0] faults, irq_enable;
    wire irq_pending = |(faults & irq_enable);
    wire host_write = finish && write_frame && !reset;
    wire control = host_write && addr == CONTROL;
    wire run_request = control && data == 1 && !dirty && !faulted && !stop_pending;
    wire stop_request = control && data == 2;
    wire abort_request = control && data == 4;
    wire reset_request = control && data == 8;
    wire apply_request = control && data == 16 && !running && valid_apply;
    wire clear_engine = reset || reset_request || apply_request;
    wire [ADDR_WIDTH-1:0] pc;
    wire delay_active;
    wire stop_now = (stop_pending || stop_request) && pc == idle_pc && !delay_active;
    wire run_cycle = (running || run_request) && !stop_now && !abort_request && !clear_engine;

    // Initialize one word per system clock after power-up. Program data
    // uses plain write-enabled flops and has no reset on individual bits.
    localparam integer PROGRAM_DEPTH = 1 << ADDR_WIDTH;
    reg [15:0] program_words [0:PROGRAM_DEPTH-1];
    reg [PROGRAM_DEPTH-1:0] fetch_select;
    wire [ADDR_WIDTH-1:0] fetch_address;
    wire fetch_update;
    wire [15:0] fetched_instruction;

    // Store the decoded address alongside PC. Each select bit drives one
    // instruction word, avoiding a high-fanout binary select at retirement.
    genvar word_index, bit_index;
    generate
        for (word_index=0; word_index<PROGRAM_DEPTH; word_index=word_index+1) begin : g_fetch_select
            localparam [ADDR_WIDTH-1:0] WORD_ADDR = word_index;
            always @(posedge clk)
                if (fetch_update) fetch_select[word_index] <= fetch_address == WORD_ADDR;
        end
        for (bit_index=0; bit_index<16; bit_index=bit_index+1) begin : g_fetch_bit
            wire [PROGRAM_DEPTH-1:0] candidates;
            for (word_index=0; word_index<PROGRAM_DEPTH; word_index=word_index+1) begin : g_word
                assign candidates[word_index] = fetch_select[word_index] & program_words[word_index][bit_index];
            end
            assign fetched_instruction[bit_index] = |candidates;
        end
    endgenerate
    reg [ADDR_WIDTH-1:0] scrub_addr;
    wire program_addr = addr[6] && (ADDR_WIDTH == 6 || !addr[5]);
    wire program_write = host_write && !running && program_addr;
    wire [ADDR_WIDTH-1:0] program_wr_addr = scrubbing ? scrub_addr : addr[ADDR_WIDTH-1:0];
    always @(posedge clk) begin
        if (reset) begin
            scrubbing <= 1;
            scrub_addr <= 0;
        end else if (scrubbing) begin
            scrub_addr <= scrub_addr + 1'b1;
            if (&scrub_addr) scrubbing <= 0;
        end
        if (!reset && (scrubbing || program_write))
            program_words[program_wr_addr] <= scrubbing ? 16'd0 : data;
    end

    wire tx_empty, tx_full, rx_empty, rx_full, tx_pop, rx_push, rx_drop;
    wire [15:0] tx_head, rx_head, rx_word;
    wire [TX_LOG_DEPTH:0] tx_level;
    localparam integer RX_LOG_DEPTH = 3;
    wire [RX_LOG_DEPTH:0] rx_level;
    wire host_tx = host_write && addr == TX && !tx_full;
    // Only this management frame can pop the RX head. The engine may append
    // data while the frame is open, so the captured head remains reserved.
    wire host_rx = finish && !write_frame && valid_frame && addr == RX && !reset;
    pio_fifo #(.LOG_DEPTH(TX_LOG_DEPTH)) tx_fifo (
        .clk(clk), .clear(clear_engine), .push(host_tx), .pop(tx_pop),
        .write_data(data), .head(tx_head), .empty(tx_empty), .full(tx_full), .level(tx_level)
    );
    pio_fifo #(.LOG_DEPTH(RX_LOG_DEPTH)) rx_fifo (
        .clk(clk), .clear(clear_engine), .push(rx_push), .pop(host_rx),
        .write_data(rx_word), .head(rx_head), .empty(rx_empty), .full(rx_full), .level(rx_level)
    );

    reg [15:0] phase;
    wire tick = run_cycle && phase == 0 && !pad_fault;
    always @(posedge clk) begin
        if (clear_engine) phase <= (reset ? 16'd1 : apply_request ? sh_div : divider) - 1'b1;
        else if (run_cycle) phase <= tick ? divider - 1'b1 : phase - 1'b1;
    end

    (* async_reg = "true" *) reg [12:0] pins_meta, pins_sync;
    always @(posedge clk) begin
        if (clear_engine) begin
            pins_meta <= 0;
            pins_sync <= 0;
        end else begin
            pins_meta <= {uio_in,ui_in[4:0]};
            pins_sync <= pins_meta;
        end
    end

    wire [15:0] pin_values;
    wire [7:0] pin_dirs;
    wire stalled, wait_stalled, illegal, pin_fault, boundary;
    wire watched_low;
    pio_engine #(.ADDR_WIDTH(ADDR_WIDTH), .ENABLE_CRC(ENABLE_CRC)) engine (
        .clk(clk), .clear(clear_engine), .tick(tick), .instruction(fetched_instruction),
        .pins({pins_sync[12:5],3'b000,pins_sync[4:0]}),
        .wrap_bottom(reset ? {ADDR_WIDTH{1'b0}} :
                     apply_request ? sh_wrap[ADDR_WIDTH-1:0] : wrap_bottom),
        .wrap_top(wrap_top), .full_image(full_image),
        .in_base(inputs[3:0]), .jmp_pin(inputs[7:4]), .out_base(out_base),
        .set_base(set_base), .side_base(side[3:0]), .out_mask(out_mask), .set_mask(set_mask),
        .side_mask(side_mask), .out_unclaimed(out_unclaimed), .set_unclaimed(set_unclaimed),
        .side_unclaimed(side_unclaimed), .watch_mask(WATCH_OPEN_DRAIN ? drain : 8'd0), .watched_low(watched_low),
        .side_count(side[6:4]), .side_optional(side[7]), .side_pindir(side[8]),
        .in_right(shifts[0]), .out_right(shifts[1]), .autopush(shifts[2]), .autopull(shifts[3]),
        .push_threshold(thresholds[4:0]), .pull_threshold(thresholds[9:5]),
        .reset_values(reset ? 16'd0 : apply_request ?
                      (sh_idle | sh_safe_value) : {safe_value,idle}),
        .reset_dirs(reset ? 8'd0 : apply_request ? sh_reset_oe[15:8] : reset_oe),
        .tx_empty(tx_empty), .rx_full(rx_full), .tx_head(tx_head), .tx_pop(tx_pop),
        .rx_push(rx_push), .rx_drop(rx_drop), .rx_word(rx_word), .pc(pc),
        .fetch_address(fetch_address), .fetch_update(fetch_update),
        .pin_values(pin_values), .pin_dirs(pin_dirs), .stalled(stalled),
        .wait_stalled(wait_stalled), .delay_active(delay_active),
        .illegal_fault(illegal), .pin_fault(pin_fault), .boundary_fault(boundary)
    );

    reg [15:0] stall_age;
    // WAIT and general stall ages coincide until the stalled instruction
    // retires. One saturating counter feeds both runtime limits.
    wire watch = stalled && (pc != idle_pc || watched_low);
    wire [15:0] next_age = (&stall_age) ? stall_age : stall_age + 1'b1;
    wire wait_timeout = watch && wait_stalled && wait_limit != 0 && next_age >= wait_limit;
    wire stall_timeout = watch && !wait_timeout && stall_limit != 0 && next_age >= stall_limit;
    assign pad_fault = running && !clear_engine && |(pin_dirs & pin_values[15:8] & drain);
    wire [5:0] new_fault = {illegal,boundary,pin_fault || pad_fault,abort_request,stall_timeout,wait_timeout};
    wire pad_active = running && !faulted && !(|(pin_dirs & pin_values[15:8] & drain));
    assign uo_out = reset ? 7'd0 : pad_active ? pin_values[6:0] & exclusive[6:0] : idle[6:0];
    assign uio_oe = reset ? 8'd0 : pad_active ? pin_dirs & (exclusive[15:8] | drain) : safe_oe;
    assign uio_out = reset ? 8'd0 : pad_active ? pin_values[15:8] & pin_dirs & exclusive[15:8] : safe_value;

    always @* begin
        read_valid = 1;
        read_data = 0;
        case (read_addr)
            STATUS: read_data = {5'd0,dirty,stop_pending,irq_pending,rx_full,rx_empty,
                                 tx_full,tx_empty,(|faults),full_image,(wrap_bottom >> 5) != 0,running};
            FAULT: read_data = {10'd0,faults};
            IRQ: read_data = {irq_pending,9'd0,irq_enable};
            RX: begin
                read_valid = !rx_empty;
                read_data = rx_empty ? 16'd0 : rx_head;
            end
            LEVEL: begin
                read_data[15:8] = {{(7-RX_LOG_DEPTH){1'b0}},rx_level};
                read_data[TX_LOG_DEPTH:0] = tx_level;
            end
            EVENTS: read_data = {14'd0,access_error,overrun};
            7'h08: read_data = sh_div;
            7'h09: read_data = sh_wait;
            7'h0a: read_data = sh_stall;
            7'h10: read_data = {4'd0,sh_wrap};
            7'h11: read_data = {9'd0,sh_scope};
            7'h12: read_data = {7'd0,sh_side};
            7'h13: read_data = {8'd0,sh_in};
            7'h14: read_data = {7'd0,sh_out};
            7'h15: read_data = {7'd0,sh_set};
            7'h16: read_data = {12'd0,sh_shift};
            7'h17: read_data = {6'd0,sh_threshold};
            7'h18: read_data = sh_exclusive;
            7'h19: read_data = sh_drain;
            7'h1a: read_data = sh_idle;
            7'h1b: read_data = sh_safe_oe;
            7'h1c: read_data = sh_safe_value;
            7'h1d: read_data = sh_reset_oe;
            default: begin
                read_valid = read_addr[6] && (ADDR_WIDTH == 6 || !read_addr[5]);
                if (read_valid) read_data = program_words[read_addr[ADDR_WIDTH-1:0]];
            end
        endcase
    end

    reg config_write;
    always @* begin
        config_write = !running;
        case (addr)
            7'h08: config_write = !running && data != 0;
            7'h09,7'h0a,7'h18,7'h19,7'h1a,7'h1b,7'h1c,7'h1d: ;
            7'h10: config_write = !running && data[15:12] == 0;
            7'h11: config_write = !running && data[15:7] == 0;
            7'h12,7'h14,7'h15: config_write = !running && data[15:9] == 0;
            7'h13: config_write = !running && data[15:8] == 0;
            7'h16: config_write = !running && data[15:4] == 0;
            7'h17: config_write = !running && data[15:10] == 0;
            default: config_write = 0;
        endcase
    end
    wire legal_write = run_request || stop_request || abort_request || reset_request || apply_request ||
                       program_write || config_write || host_tx || addr == FAULT || addr == IRQ || addr == EVENTS;

    always @(posedge clk) begin
        if (reset) begin
            sh_div <= 1; sh_wait <= 0; sh_stall <= 0;
            sh_wrap <= {6'd31,6'd0}; sh_scope <= 0;
            sh_side <= 0; sh_in <= 0; sh_out <= 9'h010; sh_set <= 9'h010; sh_shift <= 0;
            sh_threshold <= {5'd16,5'd16};
            sh_exclusive <= 0; sh_drain <= 0; sh_idle <= 0;
            sh_safe_oe <= 0; sh_safe_value <= 0; sh_reset_oe <= 0;
            divider <= 1; wait_limit <= 0; stall_limit <= 0;
            wrap_bottom <= 0; wrap_top <= 31; idle_pc <= 0; full_image <= 0;
            side <= 0; inputs <= 0; out_base <= 0; set_base <= 0; shifts <= 0;
            thresholds <= {5'd16,5'd16};
            out_mask <= 16'd1; set_mask <= 16'd1; side_mask <= 0;
            out_unclaimed <= 1; set_unclaimed <= 1; side_unclaimed <= 0;
            exclusive <= 0; drain <= 0; idle <= 0;
            safe_oe <= 0; safe_value <= 0; reset_oe <= 0;
            running <= 0; dirty <= 0; stop_pending <= 0; faulted <= 0;
            overrun <= 0; access_error <= 0; faults <= 0; irq_enable <= 0;
            stall_age <= 0;
        end else begin
            if (host_write && config_write) begin
                case (addr)
                    7'h08: sh_div <= data;
                    7'h09: sh_wait <= data;
                    7'h0a: sh_stall <= data;
                    7'h10: sh_wrap <= data[11:0];
                    7'h11: sh_scope <= data[6:0];
                    7'h12: sh_side <= data[8:0];
                    7'h13: sh_in <= data[7:0];
                    7'h14: sh_out <= data[8:0];
                    7'h15: sh_set <= data[8:0];
                    7'h16: sh_shift <= data[3:0];
                    7'h17: sh_threshold <= data[9:0];
                    7'h18: sh_exclusive <= data;
                    7'h19: sh_drain <= data;
                    7'h1a: sh_idle <= data;
                    7'h1b: sh_safe_oe <= data;
                    7'h1c: sh_safe_value <= data;
                    7'h1d: sh_reset_oe <= data;
                    default: ;
                endcase
            end
            if (apply_request) begin
                divider <= sh_div; wait_limit <= sh_wait; stall_limit <= sh_stall;
                wrap_bottom <= sh_wrap[ADDR_WIDTH-1:0];
                wrap_top <= sh_wrap[6 +: ADDR_WIDTH];
                idle_pc <= sh_scope[ADDR_WIDTH-1:0];
                full_image <= sh_scope[6];
                side <= sh_side; inputs <= sh_in;
                out_base <= sh_out[3:0]; set_base <= sh_set[3:0];
                shifts <= sh_shift; thresholds <= sh_threshold;
                out_mask <= shadow_out_mask;
                set_mask <= shadow_set_mask;
                side_mask <= shadow_side_mask;
                out_unclaimed <= |(shadow_out_mask & ~shadow_claim);
                set_unclaimed <= |(shadow_set_mask & ~shadow_claim);
                side_unclaimed <= |(shadow_side_mask & ~shadow_claim);
                exclusive <= sh_exclusive; drain <= sh_drain[15:8]; idle <= sh_idle[7:0];
                safe_oe <= sh_safe_oe[15:8]; safe_value <= sh_safe_value[15:8];
                reset_oe <= sh_reset_oe[15:8];
                dirty <= 0;
            end else if (program_write) dirty <= 1;

            if (clear_engine || |new_fault || stop_now) running <= 0;
            else if (run_request) running <= 1;
            if (clear_engine || |new_fault || stop_now) stop_pending <= 0;
            else if (stop_request) stop_pending <= running;
            if (clear_engine) faulted <= 0;
            else if (|new_fault) faulted <= 1;

            if (clear_engine) stall_age <= 0;
            else if (tick) stall_age <= watch ? next_age : 16'd0;

            faults <= (faults & ~(host_write && addr == FAULT ? data[5:0] : 6'd0)) | new_fault;
            if (host_write && addr == IRQ) irq_enable <= data[5:0];
            if (clear_engine || (host_write && addr == EVENTS && data[0])) overrun <= 0;
            if (rx_drop) overrun <= 1;
            if (host_write && addr == EVENTS && data[1]) access_error <= 0;
            if (finish && (write_frame ? !legal_write : !valid_frame)) access_error <= 1;
        end
    end
endmodule

