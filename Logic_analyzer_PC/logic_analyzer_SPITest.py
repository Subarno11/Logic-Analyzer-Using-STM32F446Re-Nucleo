"""
Logic Analyzer GUI
Compatible with STM32F446 firmware by Subarno Pal
4 Channels @ 2 MHz (0.5 µs/sample), 5000 samples/capture
Protocol: GUI sends [0xBB, trig_ch, trig_edge] -> STM32 captures -> sends [0xAA, 5000 bytes]
"""

import sys
import serial
import serial.tools.list_ports
import numpy as np

from PyQt5.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QPushButton, QComboBox, QLabel, QCheckBox, QMessageBox
)
from PyQt5.QtCore import Qt, QThread, pyqtSignal, QRectF
from PyQt5.QtGui import QPainter, QPen, QColor, QFont, QPainterPath

# ── Constants ────────────────────────────────────────────────────────────────
BUFFER_SIZE      = 5000
SAMPLE_PERIOD    = 0.5e-6    # 0.5 µs per sample = 2 MHz  (ARR=7, PSC=0, CLK=16MHz)
START_BYTE       = 0xAA
CONFIG_MARKER    = 0xBB
NUM_CHANNELS     = 4

CHANNEL_COLORS = [
    QColor("#00D4FF"),   # CH0 – cyan
    QColor("#FF6B35"),   # CH1 – orange
    QColor("#9B59B6"),   # CH2 – purple
    QColor("#2ECC71"),   # CH3 – green
]
CHANNEL_NAMES = ["CH0", "CH1", "CH2", "CH3"]

BG_COLOR     = QColor("#0D1117")
GRID_COLOR   = QColor("#1E2736")
LABEL_COLOR  = QColor("#8899AA")
BORDER_COLOR = QColor("#2A3A4A")
HIGHLIGHT    = QColor("#00D4FF")
TRIG_COLOR   = QColor("#FFD700")   # gold vertical line for trigger point


# ── Serial Worker ─────────────────────────────────────────────────────────────
class SerialWorker(QThread):
    data_received = pyqtSignal(bytes)
    error         = pyqtSignal(str)

    def __init__(self, port, baud, trig_ch, trig_edge):
        super().__init__()
        self.port      = port
        self.baud      = baud
        self.trig_ch   = trig_ch
        self.trig_edge = trig_edge
        self._running  = True

    def run(self):
        try:
            ser = serial.Serial(self.port, self.baud, timeout=3)
        except serial.SerialException as e:
            self.error.emit(str(e))
            return

        # Send config packet: [0xBB, trigger_channel, trigger_edge]
        config = bytes([CONFIG_MARKER, self.trig_ch & 0x03, self.trig_edge & 0x01])
        ser.write(config)

        buf    = bytearray()
        synced = False

        while self._running:
            try:
                chunk = ser.read(256)
                if not chunk:
                    continue
                buf.extend(chunk)

                while True:
                    if not synced:
                        idx = buf.find(START_BYTE)
                        if idx == -1:
                            buf.clear()
                            break
                        buf    = buf[idx + 1:]
                        synced = True

                    if len(buf) >= BUFFER_SIZE:
                        frame  = bytes(buf[:BUFFER_SIZE])
                        buf    = buf[BUFFER_SIZE:]
                        synced = False
                        self.data_received.emit(frame)

                        # Send next config packet to trigger next capture
                        if self._running:
                            ser.write(config)
                    else:
                        break

            except serial.SerialException as e:
                self.error.emit(str(e))
                break

        try:
            ser.close()
        except Exception:
            pass

    def stop(self):
        self._running = False
        self.wait(2000)


# ── Waveform Canvas ───────────────────────────────────────────────────────────
class WaveformCanvas(QWidget):
    # Trigger is always at PRE_TRIGGER_SAMPLES = 1000 = 20% into buffer
    TRIGGER_SAMPLE = 1000

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumHeight(400)
        self.setMinimumWidth(600)
        self.setAttribute(Qt.WA_OpaquePaintEvent)

        self.data        = None
        self.channel_vis = [True] * NUM_CHANNELS
        self.zoom_start  = 0.0
        self.zoom_end    = 1.0

        self._drag_start = None
        self._drag_zoom  = None
        self.setMouseTracking(True)
        self._cursor_x   = None
        self.setFocusPolicy(Qt.StrongFocus)

    def set_data(self, raw_bytes):
        arr = np.frombuffer(raw_bytes, dtype=np.uint8)
        self.data = arr[:BUFFER_SIZE]
        self.update()

    def set_channel_visible(self, ch, visible):
        self.channel_vis[ch] = visible
        self.update()

    def reset_zoom(self):
        self.zoom_start = 0.0
        self.zoom_end   = 1.0
        self.update()

    # ── Mouse ──
    def mousePressEvent(self, ev):
        if ev.button() == Qt.LeftButton:
            self._drag_start = ev.x()
            self._drag_zoom  = (self.zoom_start, self.zoom_end)

    def mouseMoveEvent(self, ev):
        self._cursor_x = ev.x()
        if self._drag_start is not None and ev.buttons() & Qt.LeftButton:
            r  = self._plot_rect()
            dx = (ev.x() - self._drag_start) / r.width()
            z0, z1 = self._drag_zoom
            span      = z1 - z0
            new_start = max(0.0, z0 - dx)
            new_end   = min(1.0, new_start + span)
            new_start = new_end - span
            self.zoom_start = new_start
            self.zoom_end   = new_end
        self.update()

    def mouseReleaseEvent(self, ev):
        self._drag_start = None

    def wheelEvent(self, ev):
        r     = self._plot_rect()
        frac  = (ev.x() - r.left()) / r.width()
        frac  = max(0.0, min(1.0, frac))
        pivot = self.zoom_start + frac * (self.zoom_end - self.zoom_start)

        factor    = 0.85 if ev.angleDelta().y() > 0 else 1 / 0.85
        span      = max(0.001, min(1.0, (self.zoom_end - self.zoom_start) * factor))
        new_start = pivot - frac * span
        new_end   = new_start + span
        if new_start < 0:  new_start, new_end = 0.0, span
        if new_end   > 1:  new_end, new_start = 1.0, 1.0 - span
        self.zoom_start = max(0.0, new_start)
        self.zoom_end   = min(1.0, new_end)
        self.update()

    def leaveEvent(self, ev):
        self._cursor_x = None
        self.update()

    # ── Layout ──
    def _plot_rect(self):
        return QRectF(52, 20, self.width() - 72, self.height() - 66)

    def _channel_rows(self, rect):
        visible = [i for i in range(NUM_CHANNELS) if self.channel_vis[i]]
        if not visible:
            return []
        row_h = rect.height() / len(visible)
        return [(ch, rect.top() + k * row_h, row_h) for k, ch in enumerate(visible)]

    # ── Paint ──
    def paintEvent(self, ev):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, False)
        p.fillRect(self.rect(), BG_COLOR)

        rect = self._plot_rect()
        rows = self._channel_rows(rect)

        self._draw_grid(p, rect, rows)
        if self.data is not None:
            self._draw_trigger_line(p, rect)
            self._draw_waveforms(p, rect, rows)
        else:
            self._draw_placeholder(p, rect)
        self._draw_cursor(p, rect, rows)
        self._draw_axis(p, rect)
        self._draw_border(p, rect)
        p.end()

    def _draw_grid(self, p, rect, rows):
        p.setPen(QPen(GRID_COLOR, 1))
        for ch, y_top, row_h in rows:
            if y_top > rect.top() + 1:
                p.drawLine(int(rect.left()), int(y_top), int(rect.right()), int(y_top))
        for i in range(1, 10):
            x = int(rect.left() + i * rect.width() / 10)
            p.drawLine(x, int(rect.top()), x, int(rect.bottom()))

    def _draw_trigger_line(self, p, rect):
        # Trigger point is always at sample index 1000 (20% of buffer)
        trig_frac = (self.TRIGGER_SAMPLE / BUFFER_SIZE - self.zoom_start) / (self.zoom_end - self.zoom_start)
        if 0.0 <= trig_frac <= 1.0:
            tx = int(rect.left() + trig_frac * rect.width())
            pen = QPen(TRIG_COLOR, 1, Qt.DashLine)
            p.setPen(pen)
            p.drawLine(tx, int(rect.top()), tx, int(rect.bottom()))
            # Label
            p.setPen(QPen(TRIG_COLOR))
            p.setFont(QFont("Courier New", 8))
            p.drawText(tx + 3, int(rect.top()) + 12, "TRIG")

    def _draw_waveforms(self, p, rect, rows):
        i_start  = int(self.zoom_start * BUFFER_SIZE)
        i_end    = min(int(self.zoom_end * BUFFER_SIZE), BUFFER_SIZE)
        i_end    = max(i_end, i_start + 2)
        visible_n = i_end - i_start
        px_w     = max(1, int(rect.width()))
        step     = max(1, visible_n // px_w)

        for ch, y_top, row_h in rows:
            pen = QPen(CHANNEL_COLORS[ch], 2)
            p.setPen(pen)
            margin = row_h * 0.15
            y_high = y_top + margin
            y_low  = y_top + row_h - margin

            path  = QPainterPath()
            first = True
            prev_y = None

            for idx in range(i_start, i_end, step):
                val  = (int(self.data[idx]) >> ch) & 1
                frac = (idx - i_start) / visible_n
                px   = rect.left() + frac * rect.width()
                py   = y_high if val else y_low

                if first:
                    path.moveTo(px, py)
                    first = False
                else:
                    if py != prev_y:
                        path.lineTo(px, prev_y)
                        path.lineTo(px, py)
                    else:
                        path.lineTo(px, py)
                prev_y = py

            if not first:
                p.drawPath(path)

    def _draw_placeholder(self, p, rect):
        p.setPen(QPen(LABEL_COLOR))
        p.setFont(QFont("Courier New", 11))
        p.drawText(rect.toRect(), Qt.AlignCenter,
                   "No data — configure trigger and press  ▶  Start")

    def _draw_cursor(self, p, rect, rows):
        if self._cursor_x is None or self.data is None:
            return
        cx = self._cursor_x
        if not (rect.left() <= cx <= rect.right()):
            return

        p.setPen(QPen(QColor(255, 255, 255, 80), 1, Qt.DashLine))
        p.drawLine(int(cx), int(rect.top()), int(cx), int(rect.bottom()))

        frac       = (cx - rect.left()) / rect.width()
        sample_idx = int(self.zoom_start * BUFFER_SIZE + frac * (self.zoom_end - self.zoom_start) * BUFFER_SIZE)
        sample_idx = max(0, min(sample_idx, BUFFER_SIZE - 1))
        t_us       = sample_idx * SAMPLE_PERIOD * 1e6
        dt_us      = (sample_idx - self.TRIGGER_SAMPLE) * SAMPLE_PERIOD * 1e6

        p.setPen(QPen(Qt.white))
        p.setFont(QFont("Courier New", 9))
        lx = int(cx) + 4
        if lx + 100 > rect.right():
            lx = int(cx) - 104
        p.drawText(lx, int(rect.top()) + 12, f"t={t_us:.1f}µs")
        p.drawText(lx, int(rect.top()) + 24, f"Δ={dt_us:+.1f}µs")

        byte_val = int(self.data[sample_idx])
        for ch, y_top, row_h in rows:
            val = (byte_val >> ch) & 1
            p.setPen(QPen(CHANNEL_COLORS[ch]))
            p.drawText(lx, int(y_top + row_h * 0.5) + 5, "H" if val else "L")

    def _draw_axis(self, p, rect):
        p.setFont(QFont("Courier New", 9))
        for i in range(6):
            frac       = i / 5
            sample_idx = min(int((self.zoom_start + frac * (self.zoom_end - self.zoom_start)) * BUFFER_SIZE), BUFFER_SIZE - 1)
            t_us       = sample_idx * SAMPLE_PERIOD * 1e6
            x          = int(rect.left() + frac * rect.width())
            p.setPen(QPen(LABEL_COLOR))
            p.drawText(x - 22, int(rect.bottom()) + 16, f"{t_us:.0f}µs")

        for ch, y_top, row_h in self._channel_rows(rect):
            p.setPen(QPen(CHANNEL_COLORS[ch]))
            p.drawText(4, int(y_top + row_h * 0.5) + 5, CHANNEL_NAMES[ch])

    def _draw_border(self, p, rect):
        p.setPen(QPen(BORDER_COLOR, 1))
        p.drawRect(rect.toRect())


# ── Main Window ───────────────────────────────────────────────────────────────
class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Logic Analyzer  |  STM32F446")
        self.resize(1150, 660)
        self._serial_worker  = None
        self._capture_count  = 0
        self._apply_style()
        self._build_ui()

    def _apply_style(self):
        self.setStyleSheet(f"""
            QMainWindow, QWidget {{
                background-color: {BG_COLOR.name()};
                color: #C9D1D9;
                font-family: 'Courier New', monospace;
                font-size: 12px;
            }}
            QPushButton {{
                background: #1C2A3A; color: #C9D1D9;
                border: 1px solid {BORDER_COLOR.name()};
                border-radius: 4px; padding: 5px 14px;
            }}
            QPushButton:hover   {{ background: #2A3D52; border-color: {HIGHLIGHT.name()}; }}
            QPushButton:pressed {{ background: #0A1525; }}
            QPushButton#start   {{ color: #2ECC71; border-color: #2ECC71; }}
            QPushButton#stop    {{ color: #E74C3C; border-color: #E74C3C; }}
            QComboBox {{
                background: #1C2A3A; border: 1px solid {BORDER_COLOR.name()};
                border-radius: 4px; padding: 4px 8px; color: #C9D1D9;
            }}
            QComboBox QAbstractItemView {{
                background: #1C2A3A; selection-background-color: #2A3D52;
            }}
            QLabel   {{ color: #8899AA; }}
            QCheckBox {{ color: #C9D1D9; spacing: 6px; }}
            QCheckBox::indicator {{
                width: 14px; height: 14px;
                border: 1px solid {BORDER_COLOR.name()};
                border-radius: 3px; background: #1C2A3A;
            }}
            QCheckBox::indicator:checked {{ background: {HIGHLIGHT.name()}; }}
            QStatusBar {{
                background: #0D1117; color: #556677;
                border-top: 1px solid {BORDER_COLOR.name()};
            }}
        """)

    def _build_ui(self):
        central = QWidget()
        self.setCentralWidget(central)
        root = QVBoxLayout(central)
        root.setContentsMargins(10, 8, 10, 4)
        root.setSpacing(6)

        # ── Row 1: Connection ──
        row1 = QHBoxLayout()
        row1.setSpacing(8)

        row1.addWidget(QLabel("Port:"))
        self.port_combo = QComboBox()
        self.port_combo.setMinimumWidth(120)
        self._refresh_ports()
        row1.addWidget(self.port_combo)

        refresh_btn = QPushButton("↻")
        refresh_btn.setFixedWidth(30)
        refresh_btn.clicked.connect(self._refresh_ports)
        row1.addWidget(refresh_btn)

        row1.addWidget(QLabel("Baud:"))
        self.baud_combo = QComboBox()
        for b in ["9600", "57600", "115200", "230400"]:
            self.baud_combo.addItem(b)
        self.baud_combo.setCurrentText("115200")
        row1.addWidget(self.baud_combo)

        row1.addSpacing(16)

        # ── Trigger config ──
        trig_label = QLabel("Trigger:")
        trig_label.setStyleSheet("color: #FFD700; font-weight: bold;")
        row1.addWidget(trig_label)

        row1.addWidget(QLabel("Channel:"))
        self.trig_ch_combo = QComboBox()
        for ch in CHANNEL_NAMES:
            self.trig_ch_combo.addItem(ch)
        self.trig_ch_combo.setMinimumWidth(70)
        row1.addWidget(self.trig_ch_combo)

        row1.addWidget(QLabel("Edge:"))
        self.trig_edge_combo = QComboBox()
        self.trig_edge_combo.addItem("↓  Falling  (UART/I2C)", 0)
        self.trig_edge_combo.addItem("↑  Rising   (SPI CLK)",  1)
        self.trig_edge_combo.setMinimumWidth(170)
        row1.addWidget(self.trig_edge_combo)

        row1.addSpacing(16)

        self.start_btn = QPushButton("▶  Start")
        self.start_btn.setObjectName("start")
        self.start_btn.clicked.connect(self._start)
        row1.addWidget(self.start_btn)

        self.stop_btn = QPushButton("■  Stop")
        self.stop_btn.setObjectName("stop")
        self.stop_btn.setEnabled(False)
        self.stop_btn.clicked.connect(self._stop)
        row1.addWidget(self.stop_btn)

        row1.addStretch()

        # ── Row 2: Channel visibility + zoom ──
        row2 = QHBoxLayout()
        row2.setSpacing(8)

        row2.addWidget(QLabel("Channels:"))
        self._ch_checks = []
        for ch in range(NUM_CHANNELS):
            cb = QCheckBox(CHANNEL_NAMES[ch])
            cb.setChecked(True)
            cb.setStyleSheet(
                f"QCheckBox {{ color: {CHANNEL_COLORS[ch].name()}; }}"
                f"QCheckBox::indicator:checked {{ background: {CHANNEL_COLORS[ch].name()}; }}"
            )
            cb.stateChanged.connect(lambda state, c=ch: self._toggle_channel(c, state))
            row2.addWidget(cb)
            self._ch_checks.append(cb)

        row2.addStretch()
        zoom_reset = QPushButton("⊙ Reset Zoom")
        zoom_reset.clicked.connect(lambda: self.canvas.reset_zoom())
        row2.addWidget(zoom_reset)

        root.addLayout(row1)
        root.addLayout(row2)

        # ── Waveform canvas ──
        self.canvas = WaveformCanvas()
        root.addWidget(self.canvas, 1)

        hint = QLabel("  Scroll to zoom · Drag to pan · Hover for time/Δt from trigger  ·  Gold line = trigger point")
        hint.setStyleSheet("color: #445566; font-size: 10px;")
        root.addWidget(hint)

        self.status = self.statusBar()
        self.status.showMessage("Ready — configure trigger, select port and press  ▶  Start")

    def _refresh_ports(self):
        self.port_combo.clear()
        ports = serial.tools.list_ports.comports()
        for p in ports:
            self.port_combo.addItem(p.device)
        if not ports:
            self.port_combo.addItem("(no ports found)")

    def _toggle_channel(self, ch, state):
        self.canvas.set_channel_visible(ch, state == Qt.Checked)

    def _start(self):
        port = self.port_combo.currentText()
        if not port or port.startswith("("):
            QMessageBox.warning(self, "No Port", "Please select a valid serial port.")
            return

        baud      = int(self.baud_combo.currentText())
        trig_ch   = self.trig_ch_combo.currentIndex()
        trig_edge = self.trig_edge_combo.currentData()

        self._capture_count = 0
        self._serial_worker = SerialWorker(port, baud, trig_ch, trig_edge)
        self._serial_worker.data_received.connect(self._on_data)
        self._serial_worker.error.connect(self._on_error)
        self._serial_worker.start()

        self.start_btn.setEnabled(False)
        self.stop_btn.setEnabled(True)
        self.trig_ch_combo.setEnabled(False)
        self.trig_edge_combo.setEnabled(False)

        edge_str = "Rising ↑" if trig_edge else "Falling ↓"
        self.status.showMessage(
            f"Connected {port} @ {baud} — trigger: {CHANNEL_NAMES[trig_ch]} {edge_str} — waiting…"
        )

    def _stop(self):
        if self._serial_worker:
            self._serial_worker.stop()
            self._serial_worker = None
        self.start_btn.setEnabled(True)
        self.stop_btn.setEnabled(False)
        self.trig_ch_combo.setEnabled(True)
        self.trig_edge_combo.setEnabled(True)
        self.status.showMessage(f"Stopped — {self._capture_count} capture(s) received.")

    def _on_data(self, raw: bytes):
        self._capture_count += 1
        self.canvas.set_data(raw)
        span_us = BUFFER_SIZE * SAMPLE_PERIOD * 1e6
        trig_ch   = self.trig_ch_combo.currentIndex()
        trig_edge = self.trig_edge_combo.currentData()
        edge_str  = "↑ Rising" if trig_edge else "↓ Falling"
        self.status.showMessage(
            f"Capture #{self._capture_count}  ·  {BUFFER_SIZE} samples  ·  "
            f"{span_us:.0f} µs window  ·  2 MHz sample rate  ·  "
            f"Trigger: {CHANNEL_NAMES[trig_ch]} {edge_str}"
        )

    def _on_error(self, msg: str):
        self.status.showMessage(f"Serial error: {msg}")
        self._stop()

    def closeEvent(self, ev):
        self._stop()
        ev.accept()


# ── Entry point ───────────────────────────────────────────────────────────────
if __name__ == "__main__":
    app = QApplication(sys.argv)
    win = MainWindow()
    win.show()
    sys.exit(app.exec_())