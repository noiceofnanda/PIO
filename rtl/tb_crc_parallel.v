// Compare the actual combinational CRC datapath against a bit-level reference.
module tb_crc_parallel;
  reg [15:0] instruction, state, poly, data, pins;
  reg clk=0, clear=1, tick=0;
  task pulse;
    begin #1; clk=1; #1; clk=0; #1; end
  endtask
  reg [15:0] expected;
  reg [31:0] seed = 32'h5339600;
  integer v,n,b;
  pio_engine dut(.clk(clk), .clear(clear), .tick(tick),
      .instruction(instruction), .pins(pins), .in_base(4'd0),
      .wrap_bottom(6'd0), .wrap_top(6'd63), .full_image(1'b1),
      .side_count(3'd0), .side_optional(1'b0), .side_pindir(1'b0),
      .out_unclaimed(1'b0), .set_unclaimed(1'b0), .side_unclaimed(1'b0),
      .reset_values(16'd0), .reset_dirs(8'd0), .side_mask(16'd0),
      .out_mask(16'd0), .set_mask(16'd0));
  initial begin
    force dut.crc_state = state;
    pulse; clear=0;
    for (v=0; v<4096; v=v+1) begin
      state = $random(seed);
      poly = $random(seed);
      data = $random(seed);
      case(v)
        0: poly=0;
        1: poly=16'hffff;
        2: poly=16'ha001;
        3: poly=16'h8408;
        4: poly=16'h8005;
      endcase
      // Retire MOV CRCPOLY, PINS immediately before testing CRC STEP.
      pins=poly; instruction=16'ha0e0; tick=1;
      pulse; tick=0;
      if (dut.crc_poly !== poly) $fatal(1,"MOV CRCPOLY failed");
      pins=data;
      expected = state;
      for (n=1;n<=16;n=n+1) begin
        expected=(expected>>1)^((expected[0]^data[n-1])?poly:16'd0);
        instruction = 16'he000 | (n & 15);
        #1;
        if (dut.crc_result !== expected)
          $fatal(1,"CRC mismatch poly=%h data=%h state=%h count=%d got=%h exp=%h",poly,data,state,n,dut.crc_result,expected);
      end
    end
    $display("PASS CRC comparisons: 65536");
    $finish;
  end
endmodule
