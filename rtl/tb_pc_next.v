`timescale 1ns/1ps
module check_pc #(parameter WIDTH = 6)(output reg done = 0);
    reg [WIDTH-1:0] pc, bottom, top;
    reg full, retire, local_taken, computed_taken;
    reg [4:0] local_target;
    reg [15:0] value;
    wire [WIDTH-1:0] next_pc;
    wire commit, fault;
    integer mode, current, wrap_at_edge, kind, target, ready;
    integer bank, base, candidate, expected_pc, cases;
    reg expected_fault;

    pio_pc_next #(.ADDR_WIDTH(WIDTH)) dut (
        .pc(pc), .wrap_bottom(bottom), .wrap_top(top), .full_image(full),
        .retire(retire), .local_taken(local_taken), .local_target(local_target),
        .computed_taken(computed_taken), .computed_value(value),
        .next_pc(next_pc), .commit(commit), .boundary_fault(fault)
    );

    initial begin
        cases = 0;
        for (mode = 0; mode < (WIDTH == 6 ? 2 : 1); mode = mode + 1)
        for (current = 0; current < (1 << WIDTH); current = current + 1)
        for (wrap_at_edge = 0; wrap_at_edge < 2; wrap_at_edge = wrap_at_edge + 1)
        for (kind = 0; kind < 3; kind = kind + 1)
        for (target = 0; target < 64; target = target + 1)
        for (ready = 0; ready < 2; ready = ready + 1) begin
            bank = current / 32;
            base = mode == 1 ? 0 : bank * 32;
            pc = current;
            bottom = base;
            top = wrap_at_edge == 1 ? current : (base + (current == base ? 1 : 0));
            full = mode;
            retire = ready;
            local_taken = kind == 1;
            computed_taken = kind == 2;
            local_target = target % 32;
            value = 16'hffc0 | target;
            if (kind == 1)
                candidate = bank * 32 + target % 32;
            else if (kind == 2)
                candidate = target % (1 << WIDTH);
            else if (current == top)
                candidate = base;
            else
                candidate = current + 1;
            expected_fault = ready && mode == 0 && candidate / 32 != bank;
            expected_pc = (ready && !expected_fault ? candidate : current) % (1 << WIDTH);
            #1;
            if (fault !== expected_fault || commit !== (retire && !expected_fault)
                || next_pc !== expected_pc[WIDTH-1:0])
                $fatal(1, "width=%0d pc=%0d mode=%0d kind=%0d target=%0d ready=%0d",
                       WIDTH, current, mode, kind, target, ready);
            cases = cases + 1;
        end
        $display("PASS: %0d PC cases for %0d-word memory", cases, 1 << WIDTH);
        done = 1;
    end
endmodule

module tb_pc_next;
    wire done32, done64;
    check_pc #(.WIDTH(5)) check32(done32);
    check_pc #(.WIDTH(6)) check64(done64);
    initial begin
        wait (done32 && done64);
        $finish;
    end
endmodule
