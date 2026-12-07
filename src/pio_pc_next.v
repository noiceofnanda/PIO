module pio_pc_next #(
    parameter integer ADDR_WIDTH = 6
) (
    input  wire [ADDR_WIDTH-1:0] pc,
    input  wire [ADDR_WIDTH-1:0] wrap_bottom,
    input  wire [ADDR_WIDTH-1:0] wrap_top,
    input  wire                  full_image,
    input  wire                  retire,
    input  wire                  local_taken,
    input  wire [4:0]            local_target,
    input  wire                  computed_taken,
    input  wire [15:0]           computed_value,
    output wire [ADDR_WIDTH-1:0] next_pc,
    output wire                  commit,
    output wire                  boundary_fault
);
    wire [ADDR_WIDTH-1:0] local_pc;
    wire computed_outside;
    wire full_scope;
    generate
        if (ADDR_WIDTH == 6) begin : g_two_banks
            assign local_pc = {pc[5], local_target};
            assign computed_outside = computed_value[5] != wrap_bottom[5];
            assign full_scope = full_image;
        end else begin : g_one_bank
            assign local_pc = local_target;
            assign computed_outside = 1'b0;
            assign full_scope = 1'b0;
        end
    endgenerate

    wire explicit_taken = computed_taken | local_taken;
    wire wrap_taken = pc == wrap_top;
    wire sequential_outside = !explicit_taken && !wrap_taken && (&pc[4:0]);
    // Requests originate from a validated current PC and configuration.
    // A boundary violation suppresses retirement and holds the faulting PC.
    assign boundary_fault = retire && !full_scope &&
                            (sequential_outside || (computed_taken && computed_outside));
    assign commit = retire && !boundary_fault;

    wire [ADDR_WIDTH-1:0] sequential_pc = pc + 1'b1;
    wire [ADDR_WIDTH-1:0] proposed_pc =
        computed_taken ? computed_value[ADDR_WIDTH-1:0] :
        local_taken ? local_pc :
        wrap_taken ? wrap_bottom : sequential_pc;

    assign next_pc = commit ? proposed_pc : pc;
endmodule
