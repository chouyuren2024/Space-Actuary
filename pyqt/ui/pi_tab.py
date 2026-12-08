"""第 2 分頁：蒙地卡羅法入門——用隨機撒點估計 π。

在邊長 1 的正方形裡均勻撒點，落在四分之一圓（x² + y² ≤ 1）裡的比例 ≈ π/4，所以 π ≈ 4 × 圓內點數 ÷ 總點數。
標準誤差 ≈ 4 × √(p(1−p)/n)，n 增加 100 倍，誤差只縮小 10 倍——這就是蒙地卡羅法的收斂速度 O(1/√n)。
"""

import math
import random

from PyQt6.QtCore import QPointF, QRectF, Qt, QTimer
from PyQt6.QtGui import QColor, QImage, QPainter, QPen
from PyQt6.QtWidgets import QGridLayout, QHBoxLayout, QLabel, QPushButton, QSpinBox, QVBoxLayout, QWidget

from .charts import LineChart
from .theme import ACCENT, BG_DEEP, GOLD, LINE_STRONG, RED

CANVAS = 420


class ScatterCanvas(QWidget):
    """把點畫在一張 QImage 上累積起來，不必每次重畫全部的點。"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedSize(CANVAS, CANVAS)
        self.reset()

    def reset(self):
        self.image = QImage(CANVAS, CANVAS, QImage.Format.Format_RGB32)
        self.image.fill(QColor(BG_DEEP))
        p = QPainter(self.image)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(QPen(QColor(LINE_STRONG), 2))
        p.drawRect(0, 0, CANVAS - 1, CANVAS - 1)
        p.setPen(QPen(QColor(GOLD), 2))
        p.drawArc(QRectF(-CANVAS, 0, 2 * CANVAS, 2 * CANVAS), 0, 90 * 16)  # 以左下角為圓心的四分之一圓
        p.end()
        self.update()

    def add_points(self, points):
        p = QPainter(self.image)
        inside, outside = QColor(ACCENT), QColor(RED)
        for x, y, hit in points:
            p.setPen(inside if hit else outside)
            p.drawPoint(QPointF(x * (CANVAS - 1), (1 - y) * (CANVAS - 1)))
        p.end()
        self.update()

    def paintEvent(self, _):
        QPainter(self).drawImage(0, 0, self.image)


class PiTab(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.canvas = ScatterCanvas()
        self.chart = LineChart("π 的估計值隨點數收斂（藍色區間 = ±1.96 標準誤差）", "撒點數 n（對數刻度）", "估計值", log_x=True)

        self.total_spin = QSpinBox()
        self.total_spin.setRange(100, 1_000_000)
        self.total_spin.setSingleStep(1000)
        self.total_spin.setValue(50_000)
        self.speed_spin = QSpinBox()
        self.speed_spin.setRange(10, 20_000)
        self.speed_spin.setValue(500)
        self.start_btn = QPushButton("開始撒點")
        self.start_btn.setObjectName("primary")
        self.start_btn.clicked.connect(self.toggle)
        reset_btn = QPushButton("重設")
        reset_btn.clicked.connect(self.reset)

        self.n_label = QLabel()
        self.estimate_label = QLabel()
        self.estimate_label.setObjectName("big")
        self.error_label = QLabel()
        explain = QLabel("π ≈ 4 × 圓內點數 ÷ 總點數。點數增加 100 倍，誤差只縮小約 10 倍：蒙地卡羅法的誤差 ∝ 1/√n。")
        explain.setObjectName("hint")
        explain.setWordWrap(True)

        controls = QGridLayout()
        controls.addWidget(QLabel("總點數"), 0, 0)
        controls.addWidget(self.total_spin, 0, 1)
        controls.addWidget(QLabel("每 0.03 秒撒"), 1, 0)
        controls.addWidget(self.speed_spin, 1, 1)
        buttons = QHBoxLayout()
        buttons.addWidget(self.start_btn)
        buttons.addWidget(reset_btn)

        side = QVBoxLayout()
        side.addLayout(controls)
        side.addLayout(buttons)
        side.addSpacing(12)
        side.addWidget(self.estimate_label)
        side.addWidget(self.n_label)
        side.addWidget(self.error_label)
        side.addWidget(explain)
        side.addStretch(1)

        top = QHBoxLayout()
        top.addWidget(self.canvas)
        top.addLayout(side, 1)

        layout = QVBoxLayout(self)
        layout.addLayout(top)
        layout.addWidget(self.chart, 1)

        self.timer = QTimer(self)
        self.timer.setInterval(30)
        self.timer.timeout.connect(self.step)
        self.rng = random.Random(20261115)
        self.reset()

    def reset(self):
        self.timer.stop()
        self.start_btn.setText("開始撒點")
        self.n = self.hits = 0
        self.history = []
        self.rng.seed(20261115)
        self.canvas.reset()
        self.refresh()

    def toggle(self):
        if self.timer.isActive():
            self.timer.stop()
            self.start_btn.setText("繼續")
        else:
            self.timer.start()
            self.start_btn.setText("暫停")

    def step(self):
        batch = min(self.speed_spin.value(), self.total_spin.value() - self.n)
        if batch <= 0:
            self.timer.stop()
            self.start_btn.setText("完成")
            return
        points = []
        for _ in range(batch):
            x, y = self.rng.random(), self.rng.random()
            hit = x * x + y * y <= 1
            self.hits += hit
            points.append((x, y, hit))
        self.n += batch
        # 畫布最多畫前 6 萬點，之後只更新數字，避免畫面變成一整片
        if self.n <= 60_000:
            self.canvas.add_points(points)
        self.history.append((self.n, 4 * self.hits / self.n, self.std_error()))
        self.refresh()

    def std_error(self):
        if self.n == 0:
            return 0
        p = self.hits / self.n
        return 4 * math.sqrt(p * (1 - p) / self.n)

    def refresh(self):
        if self.n == 0:
            self.estimate_label.setText("π ≈ —")
            self.n_label.setText("撒點數 0")
            self.error_label.setText("")
            self.chart.set_data([], hlines=[("真正的 π", GOLD, math.pi)], y_range=(2.6, 3.7))
            return
        est = 4 * self.hits / self.n
        self.estimate_label.setText(f"π ≈ {est:.5f}")
        self.n_label.setText(f"撒點數 {self.n:,}　圓內 {self.hits:,}")
        self.error_label.setText(f"實際誤差 {abs(est - math.pi):.5f}　標準誤差 ±{self.std_error():.5f}")
        series = [("估計值", ACCENT, [(n, v) for n, v, _ in self.history])]
        band = (ACCENT, [(n, v - 1.96 * se, v + 1.96 * se) for n, v, se in self.history])
        self.chart.set_data(series, band=band, hlines=[("真正的 π", GOLD, math.pi)], y_range=(2.6, 3.7))
