"""第 3 分頁：一個衛星設計的期望任務價值——蒙地卡羅模擬的收斂與分布。

左邊選設計，右邊即時顯示工程預算和解析公式；按「執行蒙地卡羅」後，在背景執行緒（QThread）
跑 N 次任務時間軸，畫出「累計平均 ± 1.96 標準誤差」的收斂圖和交付價值的分布。
用遊戲的固定種子跑 800 次，得到的數字和遊戲裡顯示的期望價值完全相同。
"""

import math

from PyQt6.QtCore import QThread, pyqtSignal
from PyQt6.QtWidgets import (QComboBox, QFormLayout, QGroupBox, QHBoxLayout, QLabel, QProgressBar, QPushButton,
                             QSpinBox, QVBoxLayout, QWidget)

from space_model import data as D
from space_model.mission import analyze_design, auto_propellant_kg, is_launch_blocked, make_design, payload_options_for
from space_model.timeline import monte_carlo_samples

from . import labels as L
from .charts import Histogram, LineChart
from .theme import ACCENT, GOLD

# 預設設計：高解析度影像任務的理論最佳解
DEFAULT = {"objective": "imaging", "event": "nominal", "orbit": "leo", "rocket": "pslv", "fuel": "af_m315e",
           "parts": {"power": "standard", "comm": "premium", "payload": "premium", "attitude": "standard",
                     "structure": "standard", "computer": "standard"}}


class MonteCarloWorker(QThread):
    """背景執行緒：跑 N 次模擬，每 20 次回報一次，介面不會卡住。"""

    batch = pyqtSignal(list)
    finished_all = pyqtSignal()

    def __init__(self, design, analysis, runs):
        super().__init__()
        self.design, self.analysis, self.runs = design, analysis, runs
        self.cancelled = False

    def run(self):
        chunk = []
        for value in monte_carlo_samples(self.design, D.FREE_PLAY_FEATURES, self.analysis, self.runs):
            if self.cancelled:
                return
            chunk.append(value)
            if len(chunk) == 20:
                self.batch.emit(chunk)
                chunk = []
        if chunk:
            self.batch.emit(chunk)
        self.finished_all.emit()


class DesignForm(QGroupBox):
    """選擇任務、事件、軌道、火箭、六個子系統和推進系統。改任何一項都會發出 changed 訊號。"""

    def __init__(self, on_change, parent=None):
        super().__init__("衛星設計", parent)
        self.on_change = on_change
        form = QFormLayout(self)
        self.objective = self._combo(L.OBJECTIVES, DEFAULT["objective"])
        self.event = self._combo(L.EVENTS, DEFAULT["event"])
        self.orbit = self._combo(L.ORBITS, DEFAULT["orbit"])
        self.rocket = self._combo(L.ROCKETS, DEFAULT["rocket"])
        form.addRow("任務", self.objective)
        form.addRow("太空事件", self.event)
        form.addRow("軌道", self.orbit)
        form.addRow("火箭", self.rocket)
        self.parts = {}
        for key in D.SUBSYSTEM_KEYS:
            combo = self._combo({t: L.tier_name(key, t) for t in D.TIER_IDS}, DEFAULT["parts"][key])
            self.parts[key] = combo
            form.addRow(L.SUBSYSTEMS[key], combo)
        self.fuel = self._combo(L.FUELS, DEFAULT["fuel"])
        form.addRow("推進系統", self.fuel)
        self.propellant = QSpinBox()
        self.propellant.setRange(0, D.PROPELLANT_MAX_KG)
        self.propellant.setSingleStep(D.PROPELLANT_STEP_KG)
        self.propellant.setSuffix(" kg")
        self.propellant.valueChanged.connect(lambda _: self.on_change())
        auto_btn = QPushButton("自動計算")
        auto_btn.clicked.connect(self.auto_propellant)
        row = QHBoxLayout()
        row.addWidget(self.propellant, 1)
        row.addWidget(auto_btn)
        form.addRow("推進劑", row)
        self.auto_propellant()

    def _combo(self, names, default):
        combo = QComboBox()
        for key, name in names.items():
            combo.addItem(name, key)
        combo.setCurrentIndex(combo.findData(default))
        combo.currentIndexChanged.connect(lambda _: self.on_change())
        return combo

    def design(self, propellant_kg=None):
        objective = D.OBJECTIVE_BY_ID[self.objective.currentData()]
        parts = {}
        for key, combo in self.parts.items():
            options = payload_options_for(objective) if key == "payload" else D.SUBSYSTEMS[key]
            parts[key] = next(o for o in options if o["id"] == combo.currentData())
        kg = self.propellant.value() if propellant_kg is None else propellant_kg
        return make_design(objective, D.ORBIT_BY_ID[self.orbit.currentData()], D.ROCKET_BY_ID[self.rocket.currentData()],
                           parts, D.FUEL_BY_ID[self.fuel.currentData()], kg, D.EVENT_BY_ID[self.event.currentData()])

    def auto_propellant(self):
        kg = auto_propellant_kg(self.design(propellant_kg=0))
        self.propellant.blockSignals(True)
        self.propellant.setValue(kg)
        self.propellant.blockSignals(False)
        self.on_change()


class EvTab(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.worker = None
        self.samples = []

        self.summary = QLabel()
        self.summary.setWordWrap(True)
        self.form = DesignForm(self.refresh_analysis)

        self.runs_spin = QSpinBox()
        self.runs_spin.setRange(50, 10_000)
        self.runs_spin.setSingleStep(100)
        self.runs_spin.setValue(D.EV_SIMULATION_RUNS)
        self.run_btn = QPushButton("執行蒙地卡羅")
        self.run_btn.setObjectName("primary")
        self.run_btn.clicked.connect(self.run_monte_carlo)
        self.progress = QProgressBar()
        self.result = QLabel("按下「執行蒙地卡羅」開始模擬")
        self.result.setObjectName("big")
        self.result_note = QLabel()
        self.result_note.setObjectName("hint")
        self.result_note.setWordWrap(True)

        self.convergence = LineChart("累計平均（藍線）與 95% 信賴區間", "模擬次數 n", "期望任務價值")
        self.histogram = Histogram("每一次模擬交付的任務價值（紅色 = 任務失敗，價值為 0）", "交付價值")

        run_row = QHBoxLayout()
        run_row.addWidget(QLabel("模擬次數"))
        run_row.addWidget(self.runs_spin)
        run_row.addWidget(self.run_btn)
        run_row.addWidget(self.progress, 1)

        left = QVBoxLayout()
        left.addWidget(self.form)
        left.addWidget(self.summary)
        left.addStretch(1)

        right = QVBoxLayout()
        right.addLayout(run_row)
        right.addWidget(self.result)
        right.addWidget(self.result_note)
        right.addWidget(self.convergence, 1)
        right.addWidget(self.histogram, 1)

        layout = QHBoxLayout(self)
        left_box = QWidget()
        left_box.setLayout(left)
        left_box.setFixedWidth(360)
        layout.addWidget(left_box)
        layout.addLayout(right, 1)
        self.refresh_analysis()

    def refresh_analysis(self):
        if not hasattr(self, "run_btn"):  # 表單建立時會先觸發一次，那時其他元件還沒建好
            return
        design = self.form.design()
        a = analyze_design(design)
        lines = [
            f"成本　${a['costM']:.1f}M / ${a['budgetM']}M" + ("　⚠ 超出預算" if a["overBudget"] else ""),
            f"質量　{a['wetKg']:,.0f} / {a['capacityKg']:,} kg" + ("　⚠ 火箭載不動" if a["overMass"] else ""),
        ]
        if "dv" in a:
            lines.append(f"Δv　{a['dv']:.2f} / {a['dvRequired']['total']:.2f} km/s")
        if a["complete"]:
            lines.append("任務價值因子：" + "、".join(f"{L.FACTORS[k]} {v:.0%}" for k, v in a["factors"].items()))
            rel = a["reliability"]
            lines.append(f"發射 {rel['launch']:.1%} × 展開 {rel['deploy']:.1%}，故障率 {rel['hazardPerYear']:.3f}/年")
            lines.append(f"解析公式期望值（不含運作期決策）：{a['expectedValue']:.1%}")
        if is_launch_blocked(a):
            lines.append("<span style='color:#ff5566'>這個設計不能發射（超出預算、質量，或用了事件禁止的選項）</span>")
        self.summary.setText("<br>".join(lines))
        self.run_btn.setEnabled(not is_launch_blocked(a) and not (self.worker and self.worker.isRunning()))

    def run_monte_carlo(self):
        design = self.form.design()
        analysis = analyze_design(design)
        if is_launch_blocked(analysis):
            return
        self.samples = []
        self.runs = self.runs_spin.value()
        self.progress.setRange(0, self.runs)
        self.progress.setValue(0)
        self.run_btn.setEnabled(False)
        self.worker = MonteCarloWorker(design, analysis, self.runs)
        self.worker.batch.connect(self.on_batch)
        self.worker.finished_all.connect(self.on_finished)
        self.worker.start()

    def on_batch(self, values):
        self.samples.extend(values)
        self.progress.setValue(len(self.samples))
        self.redraw()

    def on_finished(self):
        self.run_btn.setEnabled(True)
        n = len(self.samples)
        mean = sum(self.samples) / n
        same = "，和遊戲裡顯示的數字完全相同（同一個亂數種子）" if n == D.EV_SIMULATION_RUNS else ""
        self.result_note.setText(f"{n} 次模擬的平均就是期望任務價值{same}。"
                                 f"任務完全失敗的比例 {sum(v == 0 for v in self.samples) / n:.1%}。")
        self.redraw()

    def redraw(self):
        n = len(self.samples)
        if n == 0:
            return
        # 用累加的總和與平方和，O(1) 更新平均和標準誤差（不必每次重算整個陣列）
        points, band = [], []
        total = total_sq = 0.0
        step = max(1, n // 300)
        for i, v in enumerate(self.samples, start=1):
            total += v
            total_sq += v * v
            if i % step == 0 or i == n:
                mean = total / i
                var = max(0.0, total_sq / i - mean * mean)
                se = math.sqrt(var / i) if i > 1 else 0
                points.append((i, mean))
                band.append((i, mean - 1.96 * se, mean + 1.96 * se))
        mean, se = points[-1][1], (band[-1][2] - band[-1][1]) / 3.92
        self.result.setText(f"期望任務價值 {mean:.1%}　±{1.96 * se:.1%}（95%）")
        self.convergence.set_data([("累計平均", ACCENT, points)], band=(ACCENT, band),
                                  hlines=[(f"最終 {mean:.1%}", GOLD, mean)], y_range=(0, 1))
        self.histogram.set_data(self.samples, 0, 1, mean)
