import sys
import serial
import numpy as np
from PyQt6.QtWidgets import QApplication, QMainWindow, QVBoxLayout, QHBoxLayout, QWidget, QLabel, QComboBox, QPushButton
from PyQt6.QtCore import QTimer
import pyqtgraph as pg

BUFFER_SIZE = 5000
FRAME_START = 0xAA
# Locked at 0.5 µs to perfectly match your 2 MHz STM32 configuration
SAMPLING_INTERVAL_SEC = 0.125e-6  # 8 MHz Sampling Rate 

class LogicAnalyzerGUI(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("STM32 Logic Analyzer")
        self.setGeometry(100, 100, 1200, 720)

        self.current_raw_frame = None

        # UI Setup
        self.central_widget = QWidget()
        self.central_widget.setStyleSheet("background-color: #1A1A1A;")
        self.setCentralWidget(self.central_widget)
        self.layout = QVBoxLayout(self.central_widget)

        # Control Panel Configuration
        self.control_layout = QHBoxLayout()
        self.control_layout.addWidget(QLabel("Port:"))
        self.port_select = QComboBox()
        self.port_select.addItems(["COM3", "COM4", "COM5", "COM6", "COM9", "/dev/ttyACM0", "/dev/ttyUSB0"])
        self.control_layout.addWidget(self.port_select)

        self.btn_connect = QPushButton("Start Capture")
        self.btn_connect.clicked.connect(self.toggle_capture)
        self.control_layout.addWidget(self.btn_connect)
        
        self.control_layout.addWidget(QLabel("Protocol Mode:"))
        self.protocol_mode = QComboBox()
        self.protocol_mode.addItems(["UART Async", "I2C Synchronous"])
        self.protocol_mode.setCurrentIndex(1) 
        self.protocol_mode.currentIndexChanged.connect(self.update_ui_dropdowns)
        self.control_layout.addWidget(self.protocol_mode)

        self.lbl_ch1 = QLabel("SDA Source:")
        self.control_layout.addWidget(self.lbl_ch1)
        self.ch1_select = QComboBox()
        self.ch1_select.addItems(["CH0 (Red)", "CH1 (Yellow)", "CH2 (Orange)", "CH3 (White)"])
        self.ch1_select.setCurrentIndex(2) 
        self.ch1_select.currentIndexChanged.connect(self.force_ui_refresh)
        self.control_layout.addWidget(self.ch1_select)

        self.lbl_ch2 = QLabel("SCL Source:")
        self.control_layout.addWidget(self.lbl_ch2)
        self.ch2_select = QComboBox()
        self.ch2_select.addItems(["CH0 (Red)", "CH1 (Yellow)", "CH2 (Orange)", "CH3 (White)"])
        self.ch2_select.setCurrentIndex(3) 
        self.ch2_select.currentIndexChanged.connect(self.force_ui_refresh)
        self.control_layout.addWidget(self.ch2_select)

        self.control_layout.addStretch()
        self.layout.addLayout(self.control_layout)

        # Plot Graphics Window Setup
        self.win = pg.GraphicsLayoutWidget()
        self.layout.addWidget(self.win)
        
        self.plot_item = self.win.addPlot()
        self.plot_item.setLabel('bottom', 'Time', units='s')
        self.plot_item.showGrid(x=True, y=True, alpha=0.3)
        self.plot_item.setMouseEnabled(x=True, y=False) 
        self.plot_item.getAxis('left').setTicks([])
        
        self.ser = None
        self.timer = QTimer()
        self.timer.timeout.connect(self.read_serial_stream)
        
        self.update_ui_dropdowns()

    def update_ui_dropdowns(self):
        mode = self.protocol_mode.currentText()
        self.ch1_select.blockSignals(True)
        self.ch2_select.blockSignals(True)
        
        if "I2C" in mode:
            self.lbl_ch1.setText("SDA Source:")
            self.lbl_ch2.setText("SCL Source:")
            self.ch1_select.clear()
            self.ch1_select.addItems(["CH0 (Red)", "CH1 (Yellow)", "CH2 (Orange)", "CH3 (White)"])
            self.ch1_select.setCurrentIndex(2) 
            self.ch2_select.clear()
            self.ch2_select.addItems(["CH0 (Red)", "CH1 (Yellow)", "CH2 (Orange)", "CH3 (White)"])
            self.ch2_select.setCurrentIndex(3) 
        else:
            self.lbl_ch1.setText("UART RX Source:")
            self.lbl_ch2.setText("UART Baud Rate:")
            self.ch1_select.clear()
            self.ch1_select.addItems(["CH0 (Red)", "CH1 (Yellow)", "CH2 (Orange)", "CH3 (White)"])
            self.ch1_select.setCurrentIndex(0) # Default to CH0 (Red) for UART
            self.ch2_select.clear()
            self.ch2_select.addItems(["4800", "9600", "19200", "38400", "57600", "115200"])
            self.ch2_select.setCurrentText("115200") # Default to matching your STM32

        self.ch1_select.blockSignals(False)
        self.ch2_select.blockSignals(False)
        self.force_ui_refresh()

    def toggle_capture(self):
        if self.ser and self.ser.is_open:
            self.stop_capture_stream()
        else:
            try:
                port = self.port_select.currentText()
                self.ser = serial.Serial(port, 115200, timeout=0.05)
                self.ser.reset_input_buffer() 
                self.timer.start(15) 
                self.btn_connect.setText("Stop Capture")
            except Exception as e:
                print(f"Connection Error: {e}")

    def stop_capture_stream(self):
        """Safely shuts down streaming background loops without destroying current drawn plot objects."""
        self.timer.stop()
        if self.ser and self.ser.is_open:
            self.ser.close()
        self.ser = None
        self.btn_connect.setText("Start Capture")

    def read_serial_stream(self):
        if not self.ser or not self.ser.is_open:
            return
        while self.ser.in_waiting >= (BUFFER_SIZE + 1):
            byte = self.ser.read(1)
            if len(byte) == 0: break
            if byte[0] == FRAME_START:
                frame = self.ser.read(BUFFER_SIZE)
                if len(frame) == BUFFER_SIZE:
                    self.current_raw_frame = frame
                    self.process_and_plot(frame)
                    return 
                else:
                    self.ser.reset_input_buffer()
                    break

    def force_ui_refresh(self):
        if self.current_raw_frame is not None:
            self.process_and_plot(self.current_raw_frame)

    def process_and_plot(self, frame):
        data = np.frombuffer(frame, dtype=np.uint8)
        ch0 = (data >> 0) & 1
        ch1 = (data >> 1) & 1
        ch2 = (data >> 2) & 1
        ch3 = (data >> 3) & 1
        
        channels = [ch0, ch1, ch2, ch3]
        colors = ['#FF3333', '#FFFF33', '#FF8800', '#FFFFFF'] 

        self.plot_item.clear()
        time_axis = np.arange(BUFFER_SIZE) * SAMPLING_INTERVAL_SEC

        for i, ch_data in enumerate(channels):
            offset = (3 - i) * 2.5  
            step_time = np.repeat(time_axis, 2)[1:]
            step_data = np.repeat(ch_data, 2)[:-1]
            self.plot_item.plot(step_time, step_data + offset, pen=pg.mkPen(colors[i], width=2))
            
            label = pg.TextItem(f"CH{i}", color='#FFFFFF', anchor=(1, 0.5))
            label.setPos(0, offset + 0.5)
            self.plot_item.addItem(label)

        mode = self.protocol_mode.currentText()
        packet_detected = False

        if "I2C" in mode:
            sda_idx = self.ch1_select.currentIndex()
            scl_idx = self.ch2_select.currentIndex()
            if 0 <= sda_idx < 4 and 0 <= scl_idx < 4:
                packet_detected = self.decode_i2c(channels[sda_idx], channels[scl_idx], sda_idx, time_axis) 
        else:
            rx_idx = self.ch1_select.currentIndex()
            if 0 <= rx_idx < 4:
                packet_detected = self.decode_uart(channels[rx_idx], time_axis, (3 - rx_idx) * 2.5)

        # TRIGGER AUTO-FREEZE: If data hits our criteria, lock down the interface instantly
        if packet_detected:
            self.stop_capture_stream()

    def decode_uart(self, signal, time_axis, y_offset):
        try:
            baud_rate = int(self.ch2_select.currentText())
        except ValueError:
            return False
        
        # At 2MHz sampling and 115200 baud, samples_per_bit will be exactly ~17
        samples_per_bit = round(1 / (baud_rate * SAMPLING_INTERVAL_SEC))
        if samples_per_bit < 1: return False

        i = 0
        uart_packet_found = False
        
        while i < BUFFER_SIZE - (samples_per_bit * 11):
            # 1. Detect Falling Edge (High to Low transition of the Start Bit)
            if signal[i] == 1 and signal[i+1] == 0:
                start_edge_idx = i + 1
                
                # Verify it's a real start bit by checking its center point
                mid_start_bit = start_edge_idx + (samples_per_bit // 2)
                if mid_start_bit >= BUFFER_SIZE or signal[mid_start_bit] != 0:
                    i += 1
                    continue # False alarm, noise spike
                
                # 2. Start bit verified! Initialize byte assembly variables
                byte_val = 0
                valid_frame = True
                
                # 3. Sample the 8 Data Bits precisely at their centers
                for bit in range(8):
                    # Calculate the center point of the current bit
                    sample_point = mid_start_bit + ((bit + 1) * samples_per_bit)
                    
                    if sample_point < BUFFER_SIZE:
                        bit_value = signal[sample_point]
                        # Standard UART: LSB First
                        byte_val |= (bit_value << bit)
                    else:
                        valid_frame = False
                        break
                
                # 4. Verify the Stop Bit (Should be High '1')
                stop_bit_sample = mid_start_bit + (9 * samples_per_bit)
                if stop_bit_sample < BUFFER_SIZE and signal[stop_bit_sample] != 1:
                    # Framing error: Frame did not end with a high stop bit
                    valid_frame = False
                
                if valid_frame:
                    uart_packet_found = True
                    # Clean display: Show character if printable, otherwise show readable Hex
                    char_str = chr(byte_val) if 32 <= byte_val <= 126 else f"0x{byte_val:02X}"
                    
                    # Calculate time center of the whole printed block for placement
                    end_point = start_edge_idx + (10 * samples_per_bit)
                    mid_packet_time = time_axis[min((start_edge_idx + end_point) // 2, BUFFER_SIZE - 1)]
                    
                    # Render the tag above the waveform line
                    text_lbl = pg.TextItem(f"[{char_str}]", color='#00FFFF', anchor=(0.5, 0))
                    text_lbl.setPos(mid_packet_time, y_offset + 1.3)
                    self.plot_item.addItem(text_lbl)
                    
                    # Skip parsing loop index past the entire 10-bit frame safely
                    i = start_edge_idx + (10 * samples_per_bit)
                    continue
                    
            i += 1
        return uart_packet_found

    def decode_i2c(self, sda, scl, sda_channel_index, time_axis):
        i = 1
        y_offset = (3 - sda_channel_index) * 2.5 
        is_in_transaction = False
        is_address_byte = True
        any_valid_data = False 

        while i < BUFFER_SIZE - 1:
            # Look for I2C Start Condition (SDA goes Low while SCL is High)
            if not is_in_transaction:
                if sda[i-1] == 1 and sda[i] == 0 and scl[i] == 1:
                    is_in_transaction = True
                    is_address_byte = True
                    any_valid_data = True 
                    i += 1
                    continue
                i += 1
                continue

            # Look for I2C Stop Condition (SDA goes High while SCL is High)
            if scl[i] == 1 and sda[i-1] == 0 and sda[i] == 1:
                is_in_transaction = False
                i += 1
                continue

            # Look for falling edge of clock to start reading byte bits
            if scl[i-1] == 1 and scl[i] == 0:
                bit_count = 0
                bit_sample_indices = []
                j = i
                
                while j < BUFFER_SIZE - 1 and bit_count < 9:
                    if scl[j-1] == 0 and scl[j] == 1:
                        high_start = j
                        while j < BUFFER_SIZE - 1 and scl[j] == 1:
                            j += 1
                        high_end = j
                        
                        center_idx = high_start + ((high_end - high_start) // 2)
                        bit_sample_indices.append(center_idx)
                        bit_count += 1
                    else:
                        j += 1
                        
                    if bit_count == 0 and (j - i) > 1000:
                        break

                if len(bit_sample_indices) != 9:
                    is_in_transaction = False
                    i = j
                    continue

                bits = []
                for bit_idx in range(8):
                    sample_p = bit_sample_indices[bit_idx]
                    bit_val = sda[sample_p] if sample_p < BUFFER_SIZE else 1
                    bits.append(bit_val)

                byte_val = 0
                for bit_val in bits:
                    byte_val = (byte_val << 1) | bit_val

                ack_p = bit_sample_indices[8]
                ack_val = sda[ack_p] if ack_p < BUFFER_SIZE else 1
                ack_str = "ACK" if ack_val == 0 else "NACK"
                mid_packet_time = time_axis[bit_sample_indices[4]]

                if is_address_byte:
                    addr_val = byte_val >> 1
                    rw_bit = byte_val & 0x01
                    rw_str = "Read" if rw_bit == 1 else "Write"
                    display_text = f"Addr: 0x{addr_val:02X} [{rw_str}] ({ack_str})"
                    is_address_byte = False
                else:
                    char_str = chr(byte_val) if 32 <= byte_val <= 126 else "."
                    display_text = f"Data: '{char_str}' (0x{byte_val:02X})"

                text_lbl = pg.TextItem(display_text, color='#00FFFF', anchor=(0.5, 0))
                text_lbl.setPos(mid_packet_time, y_offset + 1.3)
                self.plot_item.addItem(text_lbl)

                i = bit_sample_indices[8] + 1
                continue

            i += 1
        
        return any_valid_data

if __name__ == "__main__":
    app = QApplication(sys.argv)
    app.setStyleSheet("""
        QMainWindow { background-color: #1A1A1A; }
        QLabel { color: #FFFFFF; font-weight: bold; }
        QComboBox, QPushButton { background-color: #333333; color: #FFFFFF; border: 1px solid #555555; padding: 4px; }
        QPushButton:hover { background-color: #444444; }
    """)
    gui = LogicAnalyzerGUI()
    gui.show()
    sys.exit(app.exec())