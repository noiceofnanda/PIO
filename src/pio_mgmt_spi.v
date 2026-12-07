module pio_mgmt_spi (
    input wire clk, reset, cs_n, sclk, mosi,
    output reg miso,
    output wire begin_read,
    output wire [6:0] read_addr,
    input wire [15:0] read_data,
    input wire read_valid,
    output wire finish, write_frame, valid_frame,
    output wire [6:0] frame_addr,
    output wire [15:0] write_data
);
    (* async_reg = "true" *) reg [2:0] spi_meta, spi_sync;
    reg previous_sclk;
    always @(posedge clk) begin
        if (reset) begin
            spi_meta <= 3'b100;
            spi_sync <= 3'b100;
            previous_sclk <= 0;
        end else begin
            spi_meta <= {cs_n, sclk, mosi};
            spi_sync <= spi_meta;
            previous_sclk <= spi_sync[1];
        end
    end

    reg [4:0] bit_index;
    reg [7:0] command;
    reg [15:0] payload;
    reg frame_ok;
    wire selected = !spi_sync[2];
    wire sample = selected && spi_sync[1] && !previous_sclk;
    wire launch = selected && !spi_sync[1] && previous_sclk;
    wire [7:0] next_command = {command[6:0], spi_sync[0]};
    assign begin_read = sample && bit_index == 7 && !next_command[7];
    assign read_addr = next_command[6:0];
    assign finish = sample && bit_index == 23;
    assign write_frame = command[7];
    assign frame_addr = command[6:0];
    assign valid_frame = frame_ok;
    assign write_data = {payload[14:0], spi_sync[0]};

    // Reads and writes reuse the same payload shifter. A read captures its
    // response on the eighth rising edge, then launches MSB first.
    always @(posedge clk) begin
        if (reset || !selected) begin
            bit_index <= 0;
            miso <= 0;
            frame_ok <= 0;
        end else begin
            if (sample && bit_index < 24) begin
                bit_index <= bit_index + 1'b1;
                if (bit_index < 8) begin
                    command <= next_command;
                    if (bit_index == 7) begin
                        frame_ok <= next_command[7] || read_valid;
                        payload <= begin_read ? read_data : 16'd0;
                    end
                end else if (write_frame) payload <= write_data;
            end
            if (launch && bit_index >= 8 && bit_index < 24) begin
                miso <= write_frame ? 1'b0 : payload[15];
                if (!write_frame) payload <= {payload[14:0], 1'b0};
            end
        end
    end
endmodule
