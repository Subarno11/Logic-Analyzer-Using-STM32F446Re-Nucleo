"""
Logic Analyzer GUI
Compatible with STM32F446 firmware by Subarno Pal
4 Channels @ 250 kHz (4 µs/sample), 5000 samples/capture
Protocol: 0xAA start byte, then 5000 bytes of channel data
"""

import sys
import serial
import serial.tools.list_ports
import numpy as np

from PyQt5.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QPushButton, QComboBox, QLabel, QSplitter, QStatusBar, QFrame,
    QCheckBox, QScrollBar, QToolBar, QAction, QSpinBox, QMessageBox
)
from PyQt5.QtCore import Qt, QThread, pyqtSignal, QTimer, QRectF
from PyQt5.QtGui import QPainter, QPen, QColor, QFont, QFontDatabase, QPainterPath

# ── Constants ────────────────────────────────────────────────────────────────
BUFFER_SIZE   = 5000
SAMPLE_PERIOD = 0.125e-6  # 8 MHz Sampling Rate         
START_BYTE    = 0xAA
NUM_CHANNELS  = 4

CHANNEL_COLORS = [
    QColor("#00D4FF"),   # CH0 – cyan
    QColor("#FF6B35"),   # CH1 – orange
    QColor("#9B59B6"),   # CH2 – purple
    QColor("#2ECC71"),   # CH3 – green
]
CHANNEL_NAMES = ["CH0", "CH1", "CH2", "CH3"]

BG_COLOR      = QColor("#0D1117")
GRID_COLOR    = QColor("#1E2736")
LABEL_COLOR   = QColor("#8899AA")
BORDER_COLOR  = QColor("#2A3A4A")
HIGHLIGHT     = QColor("#00D4FF")

# ── Serial Worker ─────────────────────────────────────────────────────────────
class SerialWorker(QThread):
    data_received = pyqtSignal(bytes)
    error         = pyqtSignal(str)

    def __init__(self, port, baud=115200):
        super().__init__()
        self.port   = port
        self.baud   = baud
        self._running = True

    def run(self):
        try:
            ser = serial.Serial(self.port, self.baud, timeout=2)
        except serial.SerialException as e:
            self.error.emit(str(e))
            return

        buf = bytearray()
        synced = False

        while self._running:
            try:
                chunk = ser.read(256)
                if not chunk:
                    continue
                buf.extend(chunk)

                # Sync on 0xAA start byte
                while True:
                    if not synced:
                        idx = buf.find(START_BYTE)
                        if idx == -1:
                            buf.clear()
                            break
                        buf = buf[idx + 1:]
                        synced = True

                    if len(buf) >= BUFFER_SIZE:
                        frame = bytes(buf[:BUFFER_SIZE])
                        buf   = buf[BUFFER_SIZE:]
                        synced = False
                        self.data_received.emit(frame)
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
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumHeight(400)
        self.setMinimumWidth(600)
        self.setAttribute(Qt.WA_OpaquePaintEvent)

        self.data         = None   # numpy array [BUFFER_SIZE]
        self.channel_vis  = [True] * NUM_CHANNELS
        self.zoom_start   = 0.0    # fraction 0–1
        self.zoom_end     = 1.0
        self.sample_rate  = 1 / SAMPLE_PERIOD   # Hz

        # Drag state
        self._drag_start  = None
        self._drag_zoom   = None
        self.setMouseTracking(True)
        self._cursor_x    = None

        self.setFocusPolicy(Qt.StrongFocus)

    # ── Public API ──
    def set_data(self, raw_bytes):
        arr = np.frombuffer(raw_bytes, dtype=np.uint8)
        self.data = arr[:BUFFER_SIZE]
        self.update()

    def set_channel_visible(self, ch, visible):
        self.channel_vis[ch] = visible
        self.update()

    def set_zoom(self, start, end):
        self.zoom_start = max(0.0, min(start, end - 0.001))
        self.zoom_end   = min(1.0, max(end,   start + 0.001))
        self.update()

    def reset_zoom(self):
        self.zoom_start = 0.0
        self.zoom_end   = 1.0
        self.update()

    # ── Mouse interactions ──
    def mousePressEvent(self, ev):
        if ev.button() == Qt.LeftButton:
            self._drag_start = ev.x()
            self._drag_zoom  = (self.zoom_start, self.zoom_end)

    def mouseMoveEvent(self, ev):
        self._cursor_x = ev.x()
        if self._drag_start is not None and ev.buttons() & Qt.LeftButton:
            plot_rect = self._plot_rect()
            dx = (ev.x() - self._drag_start) / plot_rect.width()
            z0, z1 = self._drag_zoom
            span = z1 - z0
            new_start = max(0.0, z0 - dx)
            new_end   = min(1.0, new_start + span)
            new_start = new_end - span
            self.zoom_start = new_start
            self.zoom_end   = new_end
        self.update()

    def mouseReleaseEvent(self, ev):
        self._drag_start = None

    def wheelEvent(self, ev):
        plot_rect = self._plot_rect()
        frac = (ev.x() - plot_rect.left()) / plot_rect.width()
        frac = max(0.0, min(1.0, frac))
        pivot = self.zoom_start + frac * (self.zoom_end - self.zoom_start)

        factor = 0.85 if ev.angleDelta().y() > 0 else 1 / 0.85
        span = (self.zoom_end - self.zoom_start) * factor
        span = max(0.001, min(1.0, span))

        new_start = pivot - frac * span
        new_end   = new_start + span
        if new_start < 0:
            new_start, new_end = 0.0, span
        if new_end > 1:
            new_end, new_start = 1.0, 1.0 - span
        self.zoom_start = max(0.0, new_start)
        self.zoom_end   = min(1.0, new_end)
        self.update()

    def leaveEvent(self, ev):
        self._cursor_x = None
        self.update()

    # ── Layout helpers ──
    def _plot_rect(self):
        left   = 52
        top    = 20
        right  = self.width()  - 20
        bottom = self.height() - 46
        return QRectF(left, top, right - left, bottom - top)

    def _channel_rows(self, rect):
        visible = [i for i in range(NUM_CHANNELS) if self.channel_vis[i]]
        n = len(visible)
        if n == 0:
            return []
        row_h = rect.height() / n
        rows  = []
        for k, ch in enumerate(visible):
            y_top = rect.top() + k * row_h
            rows.append((ch, y_top, row_h))
        return rows

    # ── Paint ──
    def paintEvent(self, ev):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, False)
        p.fillRect(self.rect(), BG_COLOR)

        rect = self._plot_rect()
        rows = self._channel_rows(rect)

        self._draw_grid(p, rect, rows)

        if self.data is not None:
            self._draw_waveforms(p, rect, rows)
        else:
            self._draw_placeholder(p, rect)

        self._draw_cursor(p, rect, rows)
        self._draw_axis(p, rect)
        self._draw_border(p, rect)

        p.end()

    def _draw_grid(self, p, rect, rows):
        pen = QPen(GRID_COLOR)
        pen.setWidth(1)
        p.setPen(pen)

        # Horizontal dividers between channels
        for ch, y_top, row_h in rows:
            if y_top > rect.top() + 1:
                p.drawLine(int(rect.left()), int(y_top),
                           int(rect.right()), int(y_top))

        # Vertical time grid (10 divisions)
        for i in range(1, 10):
            x = int(rect.left() + i * rect.width() / 10)
            p.drawLine(x, int(rect.top()), x, int(rect.bottom()))

    def _draw_waveforms(self, p, rect, rows):
        n_samples  = BUFFER_SIZE
        i_start    = int(self.zoom_start * n_samples)
        i_end      = int(self.zoom_end   * n_samples)
        i_end      = max(i_end, i_start + 2)
        i_end      = min(i_end, n_samples)
        visible_n  = i_end - i_start

        # Downsample to pixel width
        px_w = max(1, int(rect.width()))
        step = max(1, visible_n // px_w)

        for ch, y_top, row_h in rows:
            color = CHANNEL_COLORS[ch]
            pen = QPen(color)
            pen.setWidth(2)
            p.setPen(pen)

            margin = row_h * 0.15
            y_high = y_top + margin
            y_low  = y_top + row_h - margin

            mask = 1 << ch
            prev_x = None
            prev_y = None

            path = QPainterPath()
            first = True

            indices = range(i_start, i_end, step)
            for idx in indices:
                sample  = int(self.data[idx])
                val     = (sample >> ch) & 1
                frac    = (idx - i_start) / visible_n
                px      = rect.left() + frac * rect.width()
                py      = y_high if val else y_low

                if first:
                    path.moveTo(px, py)
                    first = False
                else:
                    # Draw step (horizontal then vertical)
                    if py != prev_y:
                        path.lineTo(px, prev_y)
                        path.lineTo(px, py)
                    else:
                        path.lineTo(px, py)

                prev_x, prev_y = px, py

            if not first:
                p.drawPath(path)

    def _draw_placeholder(self, p, rect):
        p.setPen(QPen(LABEL_COLOR))
        font = QFont("Courier New", 11)
        p.setFont(font)
        p.drawText(rect.toRect(), Qt.AlignCenter,
                   "No data — connect a serial port and press  ▶  Start")

    def _draw_cursor(self, p, rect, rows):
        if self._cursor_x is None or self.data is None:
            return
        cx = self._cursor_x
        if cx < rect.left() or cx > rect.right():
            return

        # Cursor line
        pen = QPen(QColor(255, 255, 255, 80))
        pen.setWidth(1)
        pen.setStyle(Qt.DashLine)
        p.setPen(pen)
        p.drawLine(int(cx), int(rect.top()), int(cx), int(rect.bottom()))

        # Time label
        frac = (cx - rect.left()) / rect.width()
        sample_idx = int(self.zoom_start * BUFFER_SIZE +
                         frac * (self.zoom_end - self.zoom_start) * BUFFER_SIZE)
        sample_idx = max(0, min(sample_idx, BUFFER_SIZE - 1))
        t_us = sample_idx * SAMPLE_PERIOD * 1e6

        label = f"{t_us:.1f} µs"
        p.setPen(QPen(Qt.white))
        font = QFont("Courier New", 9)
        p.setFont(font)
        lx = int(cx) + 4
        if lx + 80 > rect.right():
            lx = int(cx) - 84
        p.drawText(lx, int(rect.top()) + 14, label)

        # Channel values at cursor
        byte_val = int(self.data[sample_idx])
        for ch, y_top, row_h in rows:
            val = (byte_val >> ch) & 1
            p.setPen(QPen(CHANNEL_COLORS[ch]))
            p.drawText(lx, int(y_top + row_h * 0.5) + 5, f"{'H' if val else 'L'}")

    def _draw_axis(self, p, rect):
        font = QFont("Courier New", 9)
        p.setFont(font)
        p.setPen(QPen(LABEL_COLOR))

        # Time labels
        n_ticks = 5
        for i in range(n_ticks + 1):
            frac = i / n_ticks
            sample_idx = int((self.zoom_start + frac *
                              (self.zoom_end - self.zoom_start)) * BUFFER_SIZE)
            sample_idx = min(sample_idx, BUFFER_SIZE - 1)
            t_us  = sample_idx * SAMPLE_PERIOD * 1e6
            label = f"{t_us:.0f}µs"
            x = int(rect.left() + frac * rect.width())
            p.drawText(x - 20, int(rect.bottom()) + 16, label)

        # Channel labels
        for ch, y_top, row_h in self._channel_rows(rect):
            p.setPen(QPen(CHANNEL_COLORS[ch]))
            p.drawText(4, int(y_top + row_h * 0.5) + 5, CHANNEL_NAMES[ch])

    def _draw_border(self, p, rect):
        pen = QPen(BORDER_COLOR)
        pen.setWidth(1)
        p.setPen(pen)
        p.drawRect(rect.toRect())


# ── Main Window ───────────────────────────────────────────────────────────────
class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Logic Analyzer  |  STM32F446")
        self.resize(1100, 620)
        self.setStyleSheet(f"""
            QMainWindow, QWidget {{
                background-color: {BG_COLOR.name()};
                color: #C9D1D9;
                font-family: 'Courier New', monospace;
                font-size: 12px;
            }}
            QPushButton {{
                background: #1C2A3A;
                color: #C9D1D9;
                border: 1px solid {BORDER_COLOR.name()};
                border-radius: 4px;
                padding: 5px 14px;
            }}
            QPushButton:hover  {{ background: #2A3D52; border-color: {HIGHLIGHT.name()}; }}
            QPushButton:pressed {{ background: #0A1525; }}
            QPushButton#start  {{ color: #2ECC71; border-color: #2ECC71; }}
            QPushButton#stop   {{ color: #E74C3C; border-color: #E74C3C; }}
            QComboBox {{
                background: #1C2A3A;
                border: 1px solid {BORDER_COLOR.name()};
                border-radius: 4px;
                padding: 4px 8px;
                color: #C9D1D9;
            }}
            QComboBox QAbstractItemView {{
                background: #1C2A3A;
                selection-background-color: #2A3D52;
            }}
            QLabel {{ color: #8899AA; }}
            QCheckBox {{ color: #C9D1D9; spacing: 6px; }}
            QCheckBox::indicator {{
                width: 14px; height: 14px;
                border: 1px solid {BORDER_COLOR.name()};
                border-radius: 3px;
                background: #1C2A3A;
            }}
            QCheckBox::indicator:checked {{ background: {HIGHLIGHT.name()}; }}
            QStatusBar {{ background: #0D1117; color: #556677; border-top: 1px solid {BORDER_COLOR.name()}; }}
            QScrollBar:horizontal {{
                background: #0D1117; height: 10px; border: none;
            }}
            QScrollBar::handle:horizontal {{
                background: #2A3A4A; border-radius: 5px; min-width: 30px;
            }}
            QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{ width: 0; }}
        """)

        self._serial_worker = None
        self._capture_count = 0
        self._build_ui()

    def _build_ui(self):
        central = QWidget()
        self.setCentralWidget(central)
        root = QVBoxLayout(central)
        root.setContentsMargins(10, 8, 10, 4)
        root.setSpacing(6)

        # ── Top toolbar ──
        toolbar = QHBoxLayout()
        toolbar.setSpacing(10)

        toolbar.addWidget(QLabel("Port:"))
        self.port_combo = QComboBox()
        self.port_combo.setMinimumWidth(130)
        self._refresh_ports()
        toolbar.addWidget(self.port_combo)

        refresh_btn = QPushButton("↻")
        refresh_btn.setFixedWidth(32)
        refresh_btn.clicked.connect(self._refresh_ports)
        toolbar.addWidget(refresh_btn)

        toolbar.addWidget(QLabel("Baud:"))
        self.baud_combo = QComboBox()
        for b in ["9600", "57600", "115200", "230400", "460800"]:
            self.baud_combo.addItem(b)
        self.baud_combo.setCurrentText("115200")
        toolbar.addWidget(self.baud_combo)

        self.start_btn = QPushButton("▶  Start")
        self.start_btn.setObjectName("start")
        self.start_btn.clicked.connect(self._start)
        toolbar.addWidget(self.start_btn)

        self.stop_btn = QPushButton("■  Stop")
        self.stop_btn.setObjectName("stop")
        self.stop_btn.setEnabled(False)
        self.stop_btn.clicked.connect(self._stop)
        toolbar.addWidget(self.stop_btn)

        toolbar.addStretch()

        # Channel toggles
        toolbar.addWidget(QLabel("Channels:"))
        self._ch_checks = []
        for ch in range(NUM_CHANNELS):
            cb = QCheckBox(CHANNEL_NAMES[ch])
            cb.setChecked(True)
            cb.setStyleSheet(f"QCheckBox {{ color: {CHANNEL_COLORS[ch].name()}; }}"
                             f"QCheckBox::indicator:checked {{ background: {CHANNEL_COLORS[ch].name()}; }}")
            cb.stateChanged.connect(lambda state, c=ch: self._toggle_channel(c, state))
            toolbar.addWidget(cb)
            self._ch_checks.append(cb)

        toolbar.addStretch()

        zoom_reset = QPushButton("⊙ Reset Zoom")
        zoom_reset.clicked.connect(self._reset_zoom)
        toolbar.addWidget(zoom_reset)

        root.addLayout(toolbar)

        # ── Waveform area ──
        self.canvas = WaveformCanvas()
        root.addWidget(self.canvas, 1)

        # ── Zoom scroll hint ──
        hint = QLabel("  Scroll wheel to zoom · Click-drag to pan · Hover for time/value")
        hint.setStyleSheet("color: #445566; font-size: 10px;")
        root.addWidget(hint)

        # ── Status bar ──
        self.status = self.statusBar()
        self.status.showMessage("Ready — select a COM port and press Start")

    def _refresh_ports(self):
        self.port_combo.clear()
        ports = serial.tools.list_ports.comports()
        for p in ports:
            self.port_combo.addItem(p.device)
        if not ports:
            self.port_combo.addItem("(no ports found)")

    def _toggle_channel(self, ch, state):
        self.canvas.set_channel_visible(ch, state == Qt.Checked)

    def _reset_zoom(self):
        self.canvas.reset_zoom()

    def _start(self):
        port = self.port_combo.currentText()
        if not port or port.startswith("("):
            QMessageBox.warning(self, "No Port", "Please select a valid serial port.")
            return
        baud = int(self.baud_combo.currentText())

        self._serial_worker = SerialWorker(port, baud)
        self._serial_worker.data_received.connect(self._on_data)
        self._serial_worker.error.connect(self._on_error)
        self._serial_worker.start()

        self.start_btn.setEnabled(False)
        self.stop_btn.setEnabled(True)
        self.status.showMessage(f"Connected to {port} @ {baud} baud — waiting for data…")

    def _stop(self):
        if self._serial_worker:
            self._serial_worker.stop()
            self._serial_worker = None
        self.start_btn.setEnabled(True)
        self.stop_btn.setEnabled(False)
        self.status.showMessage(f"Stopped.  {self._capture_count} capture(s) received.")

    def _on_data(self, raw: bytes):
        self._capture_count += 1
        self.canvas.set_data(raw)
        span_us = BUFFER_SIZE * SAMPLE_PERIOD * 1e6
        self.status.showMessage(
            f"Capture #{self._capture_count}  ·  {BUFFER_SIZE} samples  ·  "
            f"{span_us:.0f} µs total  ·  250 kHz sample rate"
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