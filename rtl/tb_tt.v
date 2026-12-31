`timescale 1ns / 1ps
module tb_tt;
    parameter DUAL = 0;
    parameter ADDR_WIDTH = 6;
    parameter ENABLE_CRC = 1;
    reg clk=0, rst_n=0;
    always #8.333 clk=~clk;
    reg [7:0] ui=8'h20, uio=8'hff;
    wire [7:0] uo, value, oe;
`ifdef GL_TEST
    tt_um_pio_plus_v15 dut (
`else
    tt_um_pio_plus_v15 #(.DUAL(DUAL),.ADDR_WIDTH(ADDR_WIDTH),.ENABLE_CRC(ENABLE_CRC)) dut (
`endif
        .ui_in(ui), .uo_out(uo), .uio_in(uio), .uio_out(value), .uio_oe(oe),
        .ena(1'b1), .clk(clk), .rst_n(rst_n)
    );

    event final_spi_edge;
    reg [2:0] capture_protocol = 0;

`ifdef GL_TEST
    string sdf_path;
    initial begin
        if ($value$plusargs("sdf=%s", sdf_path))
            $sdf_annotate(sdf_path, dut);
    end
`endif

    task exchange;
        input [23:0] outgoing;
        input integer clocks;
        output [15:0] incoming;
        integer i;
        begin
            incoming=0;
            @(negedge clk);
            ui[5]=0;
            repeat (30) @(negedge clk);
            for (i=23; i>=24-clocks; i=i-1) begin
                ui[7]=outgoing[i];
                repeat (30) @(negedge clk);
                ui[6]=1;
                if (i==0) -> final_spi_edge;
                if (i<16) incoming={incoming[14:0],uo[7]};
                repeat (30) @(negedge clk);
                ui[6]=0;
            end
            repeat (30) @(negedge clk);
            ui[5]=1;
            repeat (30) @(negedge clk);
        end
    endtask

    task write_reg;
        input [6:0] address;
        input [15:0] data;
        reg [15:0] unused;
        begin
            exchange({1'b1,address,data},24,unused);
        end
    endtask

    task expect_read;
        input [6:0] address;
        input [15:0] expected, mask;
        reg [15:0] received;
        begin
            exchange({1'b0,address,16'd0},24,received);
            if ((received & mask) !== (expected & mask))
                $fatal(1,"read %02h expected %04h mask %04h, got %04h", address, expected, mask, received);
        end
    endtask

    task power_reset;
        begin
            @(negedge clk);
            rst_n=0;
            ui=8'h20;
            uio=8'hff;
            repeat (5) @(negedge clk);
            rst_n=1;
            repeat (70) @(negedge clk);
        end
    endtask

    task protocol;
        input [8*32-1:0] filename;
        integer file_handle, config_count, cycles, rx_count, i, fields;
        reg [6:0] address;
        reg [15:0] word, cancelled;
        reg [7:0] uo_expected, value_expected, oe_expected;
        begin
            power_reset();
            file_handle=$fopen(filename,"r");
            if (!file_handle) $fatal(1,"cannot open fixture %0s",filename);
            fields=$fscanf(file_handle,"%d %d %d",config_count,cycles,rx_count);
            if (fields != 3) $fatal(1,"fixture header");
            for (i=0; i<config_count; i=i+1) begin
                fields=$fscanf(file_handle,"%h %h",address,word);
                if (fields != 2) $fatal(1,"fixture configuration");
                write_reg(address,word);
            end
            expect_read(7,0,16'hffff);
            fork
                write_reg(0,1);
                begin
                    @final_spi_edge;
                    repeat (3) @(posedge clk);
                    case (filename)
                        "spi.txt": capture_protocol = 1;
                        "uart_tx.txt": capture_protocol = 2;
                        "i2c_write.txt": capture_protocol = 3;
                        "usb_stuffed_token.txt": capture_protocol = 4;
                        default: capture_protocol = 0;
                    endcase
                    for (i=0; i<cycles; i=i+1) begin
                        @(negedge clk);
                        fields=$fscanf(file_handle,"%h %h %h %h %h",ui[0],uio,
                                       uo_expected,value_expected,oe_expected);
                        if (fields != 5) $fatal(1,"fixture trace");
                        if ({uo[6:0],value,oe} !== {uo_expected[6:0],value_expected,oe_expected})
                            $fatal(1,"%0s cycle %0d: UO=%h UIO=%h OE=%h expected %h %h %h",
                                   filename,i,uo[6:0],value,oe,uo_expected,value_expected,oe_expected);
                    end
                    capture_protocol = 0;
                end
            join
            // Cancelling a read after its command byte leaves RX untouched.
            exchange(24'h050000,13,cancelled);
            expect_read(6,rx_count << 8,16'hffff);
            for (i=0; i<rx_count; i=i+1) begin
                fields=$fscanf(file_handle,"%h",word);
                if (fields != 1) $fatal(1,"fixture RX");
                expect_read(5,word,16'hffff);
            end
            expect_read(6,0,16'hffff);
            expect_read(2,0,16'hffff);
            write_reg(0,2);
            expect_read(1,0,16'h0201);
            $fclose(file_handle);
            $display("PASS %0s (%0d pin cycles)",filename,cycles);
        end
    endtask

    task uart_send;
        input [7:0] data;
        input integer bit_cycles;
        reg [9:0] frame;
        integer i;
        begin
            frame={1'b1,data,1'b0};
            for (i=0; i<10; i=i+1) begin
                ui[0]=frame[i];
                repeat (bit_cycles) @(negedge clk);
            end
        end
    endtask

    task uart_rx_overrun;
        integer file_handle, count, bit_cycles, fields, i, depth;
        reg [6:0] address;
        reg [15:0] word;
        begin
            power_reset();
            ui[0]=1;
            file_handle=$fopen("uart_rx.txt","r");
            if (!file_handle) $fatal(1,"cannot open UART RX configuration");
            fields=$fscanf(file_handle,"%d %d",count,bit_cycles);
            if (fields != 2 || bit_cycles <= 0) $fatal(1,"UART RX configuration header");
            for (i=0; i<count; i=i+1) begin
                fields=$fscanf(file_handle,"%h %h",address,word);
                if (fields != 2) $fatal(1,"UART RX configuration entry");
                write_reg(address,word);
            end
            $fclose(file_handle);
            expect_read(7,0,16'hffff);
            write_reg(0,1);
            repeat (bit_cycles) @(negedge clk);
`ifdef GL_TEST
            if (!$value$plusargs("rx_depth=%d", depth)) depth = 2;
`else
            depth = 8;
`endif
            for (i=0; i<depth+1; i=i+1)
                uart_send(8'h31+i,bit_cycles);
            repeat (bit_cycles) @(negedge clk);
            expect_read(6,depth << 8,16'hffff);
            expect_read(7,16'h0001,16'hffff);
            for (i=0; i<depth; i=i+1)
                expect_read(5,16'h0031+i,16'hffff);
            expect_read(6,0,16'hffff);
            expect_read(7,16'h0001,16'hffff);
            write_reg(7,1);
            expect_read(7,0,16'hffff);
            uart_send(8'ha5,bit_cycles);
            repeat (bit_cycles) @(negedge clk);
            expect_read(6,16'h0100,16'hffff);
            expect_read(5,16'h00a5,16'hffff);
            expect_read(7,0,16'hffff);
            expect_read(2,0,16'hffff);
            $display("PASS UART RX overrun, FIFO order, sticky clear and recovery");
        end
    endtask

    task ps2_send;
        input [7:0] data;
        input bad_parity, stop_bit;
        reg [10:0] frame;
        integer i;
        begin
            frame={stop_bit, (~^data) ^ bad_parity, data, 1'b0};
            for (i=0; i<11; i=i+1) begin
                ui[0]=frame[i];
                ui[1]=1;
                repeat (1800) @(negedge clk);
                ui[1]=0;
                repeat (1800) @(negedge clk);
            end
            ui[1:0]=2'b11;
        end
    endtask

    task ps2_rx;
        input reset_first;
        integer file_handle, count, fields, i;
        reg [6:0] address;
        reg [15:0] word;
        begin
            if (reset_first) power_reset();
            ui[1:0]=2'b11;
            file_handle=$fopen("ps2_rx.txt","r");
            if (!file_handle) $fatal(1,"cannot open PS/2 configuration");
            fields=$fscanf(file_handle,"%d",count);
            if (fields != 1) $fatal(1,"PS/2 configuration header");
            for (i=0; i<count; i=i+1) begin
                fields=$fscanf(file_handle,"%h %h",address,word);
                if (fields != 2) $fatal(1,"PS/2 configuration entry");
                write_reg(address,word);
            end
            $fclose(file_handle);
            write_reg(0,1);
            ps2_send(8'h1c,0,1);
            ps2_send(8'h55,1,1);
            ps2_send(8'h33,0,0);
            expect_read(6,16'h0100,16'hffff);
            expect_read(5,16'h001c,16'hffff);
            ps2_send(8'ha5,0,1);
            expect_read(6,16'h0100,16'hffff);
            expect_read(5,16'h00a5,16'hffff);
            expect_read(7,0,16'hffff);
            expect_read(2,0,16'hffff);
            if (oe !== 8'h00) $fatal(1,"PS/2 RX unexpectedly drives UIO");
            $display("PASS PS/2 RX valid bytes, parity/stop rejection and recovery");
        end
    endtask

    task usb_tx;
        begin
            protocol("usb_stuffed_token.txt");
            protocol("usb_data0.txt");
        end
    endtask

    task crc_packet;
        integer i;
        begin
            power_reset();
            // CRC-16/USB of ASCII 123456789. Stream through the four-word TX FIFO.
            write_reg(7'h40,16'h80a0); // PULL block
            write_reg(7'h41,16'ha0e6); // MOV CRCPOLY, OSR
            write_reg(7'h42,16'h80a0);
            write_reg(7'h43,16'ha0c6); // MOV CRC, OSR
            write_reg(7'h44,16'h80a0);
            write_reg(7'h45,16'ha046); // MOV Y, OSR
            write_reg(7'h46,16'h80a0);
            write_reg(7'h47,16'h6028); // OUT X, 8
            write_reg(7'h48,16'he028); // CRC STEP X, 8
            write_reg(7'h49,16'h0086); // JMP Y--, 6
            write_reg(7'h4a,16'ha08f); // MOV ISR, ~CRC
            write_reg(7'h4b,16'h8020); // PUSH block
            write_reg(7'h10,16'h02c0);
            write_reg(7'h16,16'h0002);
            write_reg(0,16);
            write_reg(4,16'ha001);
            write_reg(4,16'hffff);
            write_reg(4,16'd8);
            write_reg(0,1);
            for (i=1; i<=9; i=i+1) write_reg(4,16'h30 + i[15:0]);
            expect_read(5,16'hb4c8,16'hffff);
            expect_read(2,0,16'hffff);
            $display("PASS CRC-16/USB check word through management SPI");
        end
    endtask

    // Each engine independently echoes TX via OSR/ISR to RX.
    task lane_stress;
        integer k;
        begin
            power_reset();
            for (k=0;k<2;k=k+1) begin
                write_reg(11,k);
                write_reg('h40,'h80a0); // pull block
                write_reg('h41,'ha086); // mov isr, osr
                write_reg('h42,'h8020); // push block
                write_reg('h10,2<<6);
                write_reg(0,16);
                write_reg(4,'h1200+k);
                write_reg(4,'h3400+k);
                expect_read(6,2,'hffff);
                write_reg(0,1);
            end
            for (k=0;k<2;k=k+1) begin
                write_reg(11,k);
                expect_read(6,'h0200,'hffff);
                expect_read(5,'h1200+k,'hffff);
                write_reg(4,'h5600+k);
                expect_read(5,'h3400+k,'hffff);
                expect_read(5,'h5600+k,'hffff);
                expect_read(6,0,'hffff);
            end
            $display("PASS interleaved two-lane TX/RX FIFO ordering");
            write_reg(0,4);
            write_reg(2,4);
            write_reg('h40,'hffff);
            write_reg(0,16); write_reg(0,1);
            expect_read(2,'h20,'hffff);
            write_reg(11,0); expect_read(1,1,1);
            write_reg(4,'hcafe); expect_read(5,'hcafe,'hffff);
            expect_read(2,0,'hffff);
            $display("PASS lane 1 illegal instruction while lane 0 continues FIFO service");
        end
    endtask

    task dual_test;
        integer i;
        reg [15:0] mosi;
        reg [9:0] uart;
        begin
            power_reset();
            // SPI mode 0 on UO0..2, UI0 held high for MISO.
            ui[0]=1;
            write_reg('h40,'h88a0); write_reg('h41,'hc12f);
            write_reg('h42,'h6101); write_reg('h43,'h5201);
            write_reg('h44,'h0042); write_reg('h45,'h8120);
            write_reg('h46,'hab42);
            write_reg(8,100); write_reg('h10,6<<6);
            write_reg('h12,'h20); write_reg('h14,'h12);
            write_reg('h18,7); write_reg('h1a,1);
            write_reg(0,16); write_reg(4,'h8f00);
            write_reg(11,1); expect_read(11,1,'hffff);
            // Stopped lanes retain their claims. Rejected APPLY must be atomic.
            write_reg('h18,1); write_reg(0,16);
            expect_read(7,2,2); write_reg(7,2);
            // UART 8N1 on UO3, 32 clocks/tick.
            write_reg('h40,'h80a0); write_reg('h41,'hc027);
            write_reg('h42,'hcb00); write_reg('h43,'h6a01);
            write_reg('h44,'h0043); write_reg('h45,'hcb01);
            write_reg(8,32); write_reg('h10,5<<6);
            write_reg('h14,'h13); write_reg('h15,'h13);
            write_reg('h16,2); write_reg('h18,8); write_reg('h1a,8);
            write_reg(0,16); write_reg(4,'ha5);
            expect_read(7,0,'hffff);
            write_reg(11,0); expect_read('h40,'h88a0,'hffff);
            fork
                begin
                    write_reg(0,1); write_reg(11,1); write_reg(0,1);
                end
                begin
                    @(negedge uo[0]);
                    repeat(16) begin
                        @(posedge uo[1]);
                        if (uo[0] !== 0) $fatal(1,"SPI CS");
                        mosi={mosi[14:0],uo[2]};
                    end
                    @(posedge uo[0]);
                    if (mosi !== 16'h8f00) $fatal(1,"SPI data %h",mosi);
                end
                begin
                    @(negedge uo[3]);
                    repeat(192) @(negedge clk);
                    for(i=0;i<10;i=i+1) begin
                        if (uo[0] !== 0) $fatal(1,"no overlap");
                        uart[i]=uo[3];
                        repeat(384) @(negedge clk);
                    end
                    if (uart !== {1'b1,8'ha5,1'b0}) $fatal(1,"UART %h",uart);
                end
            join
            expect_read(6,0,'hffff);
            write_reg(0,4); expect_read(2,4,'hffff);
            write_reg(11,0); expect_read(1,1,1);
            expect_read(5,'hffff,'hffff); expect_read(2,0,'hffff);
            $display("PASS concurrent SPI and UART, claim rejection, FIFO and fault isolation");

            power_reset();
            // Both lanes may sink the same open-drain pin.
            repeat(2) begin
                write_reg('h40,'hc081); write_reg('h10,0);
                write_reg('h15,'h18); write_reg('h19,'h100);
                write_reg(0,16); write_reg(0,1); expect_read(7,0,2);
                write_reg(11,1);
            end
            write_reg(0,4);
            if ({oe,value} !== 16'h0100) $fatal(1,"shared low lost");
            write_reg(11,0); write_reg(0,4);
            if (oe !== 0) $fatal(1,"shared low stuck");
            $display("PASS shared open drain and release");

            power_reset();
            write_reg('h40,1); write_reg('h41,'h2080);
            write_reg('h42,'hc001); write_reg('h43,'hc081);
            write_reg('h10,3<<6); write_reg('h15,'h18); write_reg('h19,'h100);
            write_reg(0,16); write_reg(0,1); write_reg(0,2);
            expect_read(1,'h201,'h201);
            ui[0]=1; repeat(20) @(negedge clk);
            expect_read(2,8,'hffff);
            if (oe !== 0) $fatal(1,"unsafe after STOP");
            $display("PASS pending STOP retains pin conflict");
        end
    endtask

    reg [15:0] ignored;
    string waveform_path;
    reg [255:0] one_fixture;
    // Independent target for the expected DR path. Observe settled pins at
    // system-clock negedges and change TDO only after falling TCK.
    task jtag_scan;
        integer fd, n, i, edges, shifts, state, last_change;
        reg [6:0] addr;
        reg [15:0] data, dr, updated;
        reg prev_clk, prev_tms, prev_tdi;
        localparam RESET=0, IDLE=1, SELECT_DR=2, CAPTURE=3,
                   SHIFT=4, EXIT1=5, UPDATE=6;
        begin
            power_reset();
            fd=$fopen("jtag.txt","r");
            if (!fd || $fscanf(fd,"%d",n)!=1) $fatal(1,"JTAG header");
            for (i=0;i<n;i=i+1) begin
                if ($fscanf(fd,"%h %h",addr,data)!=2) $fatal(1,"JTAG config");
                write_reg(addr,data);
            end
            $fclose(fd);
            expect_read(7,0,16'hffff);
            write_reg(4,16'h96b3);
            edges=0; shifts=0; state=RESET; updated=0; dr=0;
            prev_clk=0; prev_tms=0; prev_tdi=0; last_change=-10;
            fork
                write_reg(0,1);
                begin
                    @final_spi_edge;
                    for (i=0;i<1000;i=i+1) begin
                        @(negedge clk);
                        if (^uo[2:0] === 1'bx || oe !== 0 || uo[6:3] !== 0)
                            $fatal(1,"unexpected JTAG pin drive");
                        if (prev_tms!=uo[0] || prev_tdi!=uo[2]) last_change=i;
                        if (!prev_clk && uo[1]) begin
                            if (i-last_change<4) $fatal(1,"TMS/TDI setup");
                            edges=edges+1;
                            if (edges<=5 && !uo[0]) $fatal(1,"short reset");
                            case (state)
                                RESET: if (!uo[0]) state=IDLE;
                                IDLE: if (uo[0]) state=SELECT_DR;
                                SELECT_DR: begin
                                    if (uo[0]) $fatal(1,"unexpected IR path");
                                    state=CAPTURE;
                                end
                                CAPTURE: begin
                                    if (uo[0]) $fatal(1,"skipped shift");
                                    dr=16'ha53d; state=SHIFT;
                                end
                                SHIFT: begin
                                    dr={uo[2],dr[15:1]}; shifts=shifts+1;
                                    if (uo[0]) state=EXIT1;
                                end
                                EXIT1: begin
                                    if (!uo[0]) $fatal(1,"unexpected pause");
                                    state=UPDATE;
                                end
                                UPDATE: begin
                                    if (uo[0]) $fatal(1,"expected idle");
                                    state=IDLE;
                                end
                            endcase
                        end
                        if (prev_clk && !uo[1]) begin
                            ui[0]=(state==SHIFT) ? dr[0] : 0;
                            if (state==UPDATE) updated=dr;
                        end
                        prev_clk=uo[1]; prev_tms=uo[0]; prev_tdi=uo[2];
                    end
                end
            join
            if (edges!=27 || shifts!=16 || state!=IDLE || prev_clk || updated!==16'h96b3)
                $fatal(1,"TAP edges=%d shifts=%d state=%d update=%h",edges,shifts,state,updated);
            expect_read(6,16'h0100,16'hffff);
            expect_read(5,16'ha53d,16'hffff);
            expect_read(6,0,16'hffff);
            expect_read(7,0,16'hffff);
            $display("PASS JTAG DR scan: 27 TCK edges, 16 shifts, target=96b3 host=a53d, idle");
        end
    endtask

    integer progress_count = 0;
    always @(posedge clk) if ($test$plusargs("progress")) begin
        progress_count = progress_count + 1;
        if (progress_count % 2000 == 0) begin
            $display("cycle %0d",progress_count);
            $fflush();
        end
    end
    initial begin
        if ($value$plusargs("waveform=%s", waveform_path)) begin
            $dumpfile(waveform_path);
            $dumpvars(1, tb_tt);
        end
        if ($test$plusargs("jtag")) begin jtag_scan(); $finish; end
        if ($test$plusargs("stress")) begin lane_stress(); $finish; end
        if ((DUAL && !$test$plusargs("protocols")) || $test$plusargs("dual")) begin dual_test(); $finish; end
        if ($test$plusargs("switch_demo")) begin
            protocol("spi.txt");
            // protocol() has checked graceful STOP and drained the SPI result.
            ps2_rx(0);
            $display("PASS SPI to PS/2 reload without reset");
            $finish;
        end
        if ($test$plusargs("ps2_only")) begin
            ps2_rx(1);
            $finish;
        end
        if ($test$plusargs("usb_only")) begin
            usb_tx();
            $finish;
        end
        if ($test$plusargs("i2c_write_only")) begin
            protocol("i2c_write.txt");
            protocol("i2c_write_nack.txt");
            $finish;
        end
        if ($value$plusargs("fixture=%s",one_fixture)) begin protocol(one_fixture); $finish; end
        if ($test$plusargs("rx_only")) begin uart_rx_overrun(); $finish; end
        if ($test$plusargs("crc_only")) begin crc_packet(); $finish; end
        if (!$test$plusargs("management_only")) begin
        protocol("spi.txt");
        protocol("spi_div1.txt");
        protocol("uart_tx.txt");
        uart_rx_overrun();
        ps2_rx(1);
        protocol("i2c_write.txt");
        protocol("i2c_write_nack.txt");
        if (ADDR_WIDTH == 6) begin
            protocol("i2c.txt");
            protocol("i2c_nack.txt");
            if (ENABLE_CRC) usb_tx();
        end
        if (ENABLE_CRC) crc_packet();
        end
        power_reset();
        // Cancel a partial write, then verify a dirty image cannot run.
        exchange(24'hc0ffff,23,ignored);
        expect_read(16'h40,0,16'hffff);
        write_reg(16'h40,16'hffff);
        write_reg(0,1);
        expect_read(1,16'h0400,16'h0401);
        expect_read(7,2,16'hffff);
        write_reg(0,16);
        write_reg(0,1);
        expect_read(2,16'h20,16'hffff);
        write_reg(2,16'h20);
        write_reg(0,1);
        expect_read(1,0,1);
        write_reg(0,8);
        expect_read(16'h40,16'hffff,16'hffff);
        $display("PASS management cancellation, dirty protection, and fault/reset (width=%0d CRC=%0d)",
                 ADDR_WIDTH, ENABLE_CRC);
        $finish;
    end

    initial begin
        #30000000;
        $fatal(1,"simulation timeout");
    end
endmodule




