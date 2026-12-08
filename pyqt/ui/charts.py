"""用 QPainter 自己畫的小圖表（不依賴 matplotlib）：折線圖（含信賴區間帶）、直方圖、漏斗圖。"""

import math

from PyQt6.QtCore import QPointF, QRectF, Qt
from PyQt6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen
from PyQt6.QtWidgets import QWidget

from .theme import ACCENT, BG_DEEP, GOLD, GREEN, LINE, ORANGE, RED, TEXT, TEXT_DIM

MARGIN = (54, 16, 16, 34)  # 左、上、右、下


def _fmt(v):
    if abs(v) >= 1000:
        return f"{v:,.0f}"
    if abs(v) >= 10:
        return f"{v:.0f}"
    return f"{v:.2f}".rstrip("0").rstrip(".") if v else "0"


class _Chart(QWidget):
    def __init__(self, title="", parent=None):
        super().__init__(parent)
        self.title = title
        self.setMinimumHeight(220)

    def plot_rect(self):
        l, t, r, b = MARGIN
        return QRectF(l, t + 14, self.width() - l - r, self.height() - t - b - 14)

    def draw_frame(self, p, x_range, y_range, x_label="", y_label="", log_x=False):
        p.fillRect(self.rect(), QColor(BG_DEEP))
        rect = self.plot_rect()
        p.setPen(QColor(TEXT))
        p.setFont(QFont("Segoe UI", 9, QFont.Weight.Bold))
        p.drawText(QRectF(8, 2, self.width() - 16, 18), Qt.AlignmentFlag.AlignLeft, self.title)
        p.setFont(QFont("Segoe UI", 8))
        grid = QPen(QColor(LINE))
        grid.setStyle(Qt.PenStyle.DotLine)
        for i in range(5):
            frac = i / 4
            y = rect.bottom() - frac * rect.height()
            p.setPen(grid)
            p.drawLine(QPointF(rect.left(), y), QPointF(rect.right(), y))
            p.setPen(QColor(TEXT_DIM))
            v = y_range[0] + frac * (y_range[1] - y_range[0])
            p.drawText(QRectF(0, y - 8, MARGIN[0] - 6, 16), Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, _fmt(v))
        for i in range(5):
            frac = i / 4
            x = rect.left() + frac * rect.width()
            if log_x:
                v = math.exp(math.log(x_range[0]) + frac * (math.log(x_range[1]) - math.log(x_range[0])))
            else:
                v = x_range[0] + frac * (x_range[1] - x_range[0])
            p.drawText(QRectF(x - 40, rect.bottom() + 4, 80, 14), Qt.AlignmentFlag.AlignHCenter, _fmt(v))
        p.drawText(QRectF(rect.left(), self.height() - 16, rect.width(), 14), Qt.AlignmentFlag.AlignHCenter, x_label)
        if y_label:
            p.save()
            p.translate(10, rect.center().y())
            p.rotate(-90)
            p.drawText(QRectF(-rect.height() / 2, -8, rect.height(), 14), Qt.AlignmentFlag.AlignHCenter, y_label)
            p.restore()
        return rect


class LineChart(_Chart):
    """折線圖。series：[(名稱, 顏色, [(x, y), ...])]；band：(顏色, [(x, 下界, 上界), ...]) 畫成半透明區間。"""

    def __init__(self, title="", x_label="", y_label="", log_x=False, parent=None):
        super().__init__(title, parent)
        self.x_label, self.y_label, self.log_x = x_label, y_label, log_x
        self.series, self.band, self.hlines = [], None, []
        self.y_range = None

    def set_data(self, series, band=None, hlines=(), y_range=None):
        self.series, self.band, self.hlines, self.y_range = series, band, list(hlines), y_range
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        xs = [x for _, _, pts in self.series for x, _ in pts] or [1, 2]
        ys = [y for _, _, pts in self.series for _, y in pts] + [y for _, y, _ in self.hlines]
        if self.band:
            ys += [v for _, lo, hi in self.band[1] for v in (lo, hi)]
        x0, x1 = (max(1, min(xs)), max(xs)) if self.log_x else (min(xs), max(xs))
        if x1 <= x0:
            x1 = x0 + 1
        y0, y1 = self.y_range or ((min(ys), max(ys)) if ys else (0, 1))
        if y1 <= y0:
            y1 = y0 + 1
        rect = self.draw_frame(p, (x0, x1), (y0, y1), self.x_label, self.y_label, self.log_x)

        def to_px(x, y):
            if self.log_x:
                fx = (math.log(max(x, x0)) - math.log(x0)) / (math.log(x1) - math.log(x0))
            else:
                fx = (x - x0) / (x1 - x0)
            fy = (y - y0) / (y1 - y0)
            return QPointF(rect.left() + fx * rect.width(), rect.bottom() - max(0, min(1, fy)) * rect.height())

        if self.band and self.band[1]:
            color, pts = self.band
            path = QPainterPath(to_px(pts[0][0], pts[0][2]))
            for x, _, hi in pts:
                path.lineTo(to_px(x, hi))
            for x, lo, _ in reversed(pts):
                path.lineTo(to_px(x, lo))
            path.closeSubpath()
            fill = QColor(color)
            fill.setAlpha(55)
            p.fillPath(path, fill)

        for label, color, y in self.hlines:
            pen = QPen(QColor(color), 1.5, Qt.PenStyle.DashLine)
            p.setPen(pen)
            a, b = to_px(x0, y), to_px(x1, y)
            p.drawLine(a, b)
            p.drawText(QRectF(rect.right() - 160, a.y() - 16, 156, 14), Qt.AlignmentFlag.AlignRight, label)

        for i, (label, color, pts) in enumerate(self.series):
            if len(pts) < 2:
                continue
            p.setPen(QPen(QColor(color), 2))
            path = QPainterPath(to_px(*pts[0]))
            for x, y in pts[1:]:
                path.lineTo(to_px(x, y))
            p.drawPath(path)
            p.drawText(QRectF(rect.left() + 8, rect.top() + 4 + i * 14, 300, 14), Qt.AlignmentFlag.AlignLeft, label)
        p.end()


class Histogram(_Chart):
    """直方圖：values 落在 [lo, hi] 的分布，另外用一條線標出平均值。"""

    def __init__(self, title="", x_label="", bins=20, parent=None):
        super().__init__(title, parent)
        self.x_label, self.bins = x_label, bins
        self.values, self.lo, self.hi, self.mean = [], 0.0, 1.0, None

    def set_data(self, values, lo=0.0, hi=1.0, mean=None):
        self.values, self.lo, self.hi, self.mean = values, lo, hi, mean
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        counts = [0] * self.bins
        width = (self.hi - self.lo) / self.bins
        for v in self.values:
            counts[min(self.bins - 1, max(0, int((v - self.lo) / width)))] += 1
        top = max(counts) if counts and max(counts) > 0 else 1
        rect = self.draw_frame(p, (self.lo, self.hi), (0, top), self.x_label, "次數")
        bar_w = rect.width() / self.bins
        for i, c in enumerate(counts):
            h = c / top * rect.height()
            color = QColor(RED if i == 0 else ACCENT)
            p.fillRect(QRectF(rect.left() + i * bar_w + 1, rect.bottom() - h, bar_w - 2, h), color)
        if self.mean is not None:
            x = rect.left() + (self.mean - self.lo) / (self.hi - self.lo) * rect.width()
            p.setPen(QPen(QColor(GOLD), 2, Qt.PenStyle.DashLine))
            p.drawLine(QPointF(x, rect.top()), QPointF(x, rect.bottom()))
            p.drawText(QRectF(x + 4, rect.top(), 140, 14), Qt.AlignmentFlag.AlignLeft, f"平均 {self.mean:.1%}")
        p.end()


class FunnelChart(_Chart):
    """搜尋漏斗：每一階段留下多少設計、花了多少時間。stages：[(標題, 數量, 說明)]。"""

    def __init__(self, title="", parent=None):
        super().__init__(title, parent)
        self.stages = []
        self.setMinimumHeight(240)

    def set_stages(self, stages):
        self.stages = stages
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.fillRect(self.rect(), QColor(BG_DEEP))
        p.setPen(QColor(TEXT))
        p.setFont(QFont("Segoe UI", 9, QFont.Weight.Bold))
        p.drawText(QRectF(8, 2, self.width() - 16, 18), Qt.AlignmentFlag.AlignLeft, self.title)
        if not self.stages:
            p.end()
            return
        rows = len(self.stages)
        row_h = (self.height() - 30) / rows
        biggest = max(math.log10(max(n, 1)) for _, n, _ in self.stages) or 1
        colors = [LINE, ACCENT, GOLD, ORANGE, GREEN]
        p.setFont(QFont("Segoe UI", 9))
        for i, (label, n, note) in enumerate(self.stages):
            # 寬度用對數，23 萬和 1 才放得進同一張圖
            frac = max(0.04, math.log10(max(n, 1)) / biggest)
            w = frac * (self.width() * 0.55)
            x = (self.width() * 0.55 - w) / 2 + 8
            y = 26 + i * row_h
            p.fillRect(QRectF(x, y, w, row_h - 6), QColor(colors[i % len(colors)]))
            p.setPen(QColor(BG_DEEP if i else TEXT))
            p.drawText(QRectF(x, y, w, row_h - 6), Qt.AlignmentFlag.AlignCenter, f"{n:,}")
            p.setPen(QColor(TEXT))
            p.drawText(QRectF(self.width() * 0.55 + 20, y, self.width() * 0.45 - 28, row_h - 6),
                       Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, f"{label}\n{note}")
        p.end()
