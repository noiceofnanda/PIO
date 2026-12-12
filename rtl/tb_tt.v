`timescale 1ns / 1ps
module tb_tt;
    parameter ADDR_WIDTH = 6;
    parameter ENABLE_CRC = 1;
    reg clk=0, rst_n=0;
    always #8.333 clk=~clk;
    reg [7:0] ui=8'h20, uio=8'hff;
    wire [7:0] uo, value, oe;
`ifdef GL_TEST
    tt_um_pio_plus_v15 dut (
`else
    tt_um_pio_plus_v15 #(.ADDR_WIDTH(ADDR_WIDTH),.ENABLE_CRC(ENABLE_CRC)) dut (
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

    reg [15:0] ignored;
    string waveform_path;
    initial begin
        if ($value$plusargs("waveform=%s", waveform_path)) begin
            $dumpfile(waveform_path);
            $dumpvars(1, tb_tt);
        end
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




