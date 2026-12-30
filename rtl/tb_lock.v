`timescale 1ns/1ps
module tb_lock;
    reg clk=0, reset=1, finish=0, wr=1;
    always #5 clk=~clk;
    reg [6:0] addr=0;
    reg [15:0] data=0;
    pio_lane dut(.clk(clk),.reset(reset),.finish(finish),.write_frame(wr),
        .valid_frame(1'b1),.ui_in(5'd0),.uio_in(8'd0),.addr(addr),.read_addr(addr),
        .data(data),.peer_exclusive(16'd0),.peer_drain(16'd0));
    task write_word(input [6:0] a,input [15:0] d);
        begin addr=a; data=d; finish=1; wr=1; @(negedge clk); end
    endtask
    integer fd,i;
    reg [15:0] word;
    reg [223:0] expected;
    wire [223:0] actual = {10'd0,dut.pc,dut.engine.x,dut.engine.y,dut.engine.isr,
        dut.engine.osr,dut.engine.crc_state,dut.engine.crc_poly,11'd0,dut.engine.delay_left,
        11'd0,dut.engine.isr_count,11'd0,dut.engine.osr_count,15'd0,dut.engine.retry,
        13'd0,dut.tx_level,12'd0,dut.rx_level,dut.rx_empty ? 16'd0 : dut.rx_head};
    initial begin
        fd=$fopen("vectors","r");
        repeat(3) @(negedge clk); reset=0; repeat(65) @(negedge clk);
        for(i=0;i<64;i=i+1) begin
            if($fscanf(fd,"%h",word)!=1) $fatal(1,"image");
            write_word(64+i,word);
        end
        if($fscanf(fd,"%d",word)!=1) $fatal(1,"shift");
        write_word('h16,word); write_word('h17,264);
        write_word('h10,63<<6); write_word('h11,64); write_word(0,16);
        for(i=0;i<3000;i=i+1) begin
            if($fscanf(fd,"%d %h %h",addr,data,expected)!=3) $fatal(1,"vector");
            finish=addr!=0; wr=addr!=5;
            if(i==0) begin finish=1; addr=0; data=1; wr=1; end
            @(negedge clk);
            if(actual!==expected) $fatal(1,"cycle %d got %h expected %h",i,actual,expected);
        end
        $display("PASS 3000 cycles"); $finish;
    end
endmodule
