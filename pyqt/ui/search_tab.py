"""第 4 分頁：理論最佳設計的三階段搜尋，以漏斗圖顯示每一階段淘汰多少設計、花多少時間。

直接對 23 萬種設計各跑 800 次蒙地卡羅要上億次模擬；三階段篩選先用便宜的解析公式刷掉絕大部分，
只對前 400 名做少量模擬、前 15 名做正式模擬。這裡同時用實測的單次模擬時間，估算「不篩選」要花多久。
"""

import time

from PyQt6.QtCore import QThread, pyqtSignal
from PyQt6.QtWidgets import (QComboBox, QHBoxLayout, QHeaderView, QLabel, QProgressBar, QPushButton, QTableWidget,
                             QTableWidgetItem, QVBoxLayout, QWidget)

from space_model import data as D
from space_model.mission import analyze_design
from space_model.search import search_best_design
from space_model.timeline import compute_expected_value

from . import labels as L
from .charts import FunnelChart


class SearchWorker(QThread):
    progress = pyqtSignal(int, int, int)  # 階段、完成數、總數
    done = pyqtSignal(object, object)  # best, stats

    def __init__(self, objective, event):
        super().__init__()
        self.objective, self.event = objective, event
        self.cancelled = False

    def run(self):
        best, stats = search_best_design(self.objective, self.event, D.FREE_PLAY_FEATURES,
                                         progress=lambda s, d, t: self.progress.emit(s, d, t),
                                         should_stop=lambda: self.cancelled)
        self.done.emit(best, stats)


def measure_run_seconds(design):
    """量一次蒙地卡羅模擬平均要幾秒，用來估算「不篩選、全部跑 800 次」需要的時間。"""
    analysis = analyze_design(design)
    t0 = time.perf_counter()
    compute_expected_value(design, D.FREE_PLAY_FEATURES, analysis, 200)
    return (time.perf_counter() - t0) / 200


class SearchTab(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.worker = None
        self.objective = QComboBox()
        for key, name in L.OBJECTIVES.items():
            self.objective.addItem(name, key)
        self.event = QComboBox()
        for key, name in L.EVENTS.items():
            self.event.addItem(name, key)
        self.start_btn = QPushButton("開始搜尋")
        self.start_btn.setObjectName("primary")
        self.start_btn.clicked.connect(self.toggle)
        self.stage_label = QLabel("選好任務和太空事件後按「開始搜尋」")
        self.progress = QProgressBar()
        self.funnel = FunnelChart("三階段篩選漏斗（寬度為對數刻度）")
        self.result = QLabel()
        self.result.setObjectName("big")
        self.note = QLabel()
        self.note.setObjectName("hint")
        self.note.setWordWrap(True)

        self.table = QTableWidget(0, 6)
        self.table.setHorizontalHeaderLabels(["期望價值", "軌道", "火箭", "零件（電力／通訊／酬載／姿態／結構／電腦）", "推進", "成本"])
        self.table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)

        bar = QHBoxLayout()
        bar.addWidget(QLabel("任務"))
        bar.addWidget(self.objective)
        bar.addWidget(QLabel("太空事件"))
        bar.addWidget(self.event)
        bar.addWidget(self.start_btn)
        bar.addStretch(1)

        layout = QVBoxLayout(self)
        layout.addLayout(bar)
        layout.addWidget(self.stage_label)
        layout.addWidget(self.progress)
        layout.addWidget(self.funnel, 1)
        layout.addWidget(self.result)
        layout.addWidget(self.note)
        layout.addWidget(QLabel("決賽 15 名（各跑正式的 800 次蒙地卡羅）"))
        layout.addWidget(self.table, 1)

    def toggle(self):
        if self.worker and self.worker.isRunning():
            self.worker.cancelled = True
            self.start_btn.setText("停止中…")
            self.start_btn.setEnabled(False)
            return
        objective = D.OBJECTIVE_BY_ID[self.objective.currentData()]
        event = D.EVENT_BY_ID[self.event.currentData()]
        self.funnel.set_stages([])
        self.table.setRowCount(0)
        self.result.setText("")
        self.note.setText("")
        self.started = time.perf_counter()
        self.worker = SearchWorker(objective, event)
        self.worker.progress.connect(self.on_progress)
        self.worker.done.connect(self.on_done)
        self.worker.start()
        self.start_btn.setText("停止")

    def on_progress(self, stage, done, total):
        names = {1: "第 1 階段：窮舉所有設計，用解析公式評分",
                 2: f"第 2 階段：前 {D.SEARCH_ANALYTIC_POOL} 名各跑 {D.SEARCH_QUICK_RUNS} 次蒙地卡羅",
                 3: f"第 3 階段：前 {D.SEARCH_FINALISTS} 名各跑 {D.EV_SIMULATION_RUNS} 次蒙地卡羅"}
        self.stage_label.setText(f"{names[stage]}　{done:,} / {total:,}")
        self.progress.setRange(0, total)
        self.progress.setValue(done)

    def on_done(self, best, stats):
        self.start_btn.setText("開始搜尋")
        self.start_btn.setEnabled(True)
        if best is None:
            self.stage_label.setText("已停止" if self.worker.cancelled else "這個情境沒有任何可以發射的設計")
            return
        elapsed = time.perf_counter() - self.started
        self.stage_label.setText(f"完成，共 {elapsed:.1f} 秒")
        self.progress.setValue(self.progress.maximum())

        s = stats["stages"]
        funnel = [("全部設計組合", s[0]["input"], f"窮舉 {s[0]['seconds']:.1f} 秒"),
                  ("可以發射的設計", s[0]["launchable"], "超出預算、質量或被事件禁止的已刪除"),
                  (s[0]["name"], s[0]["output"], "依解析公式期望值取前幾名")]
        for stage in s[1:]:
            funnel.append((stage["name"], stage["output"], f"{stage['seconds']:.1f} 秒"))
        self.funnel.set_stages(funnel)

        self.result.setText(f"理論最佳期望價值 {best['ev']:.1%}")
        key = f"{self.objective.currentData()}|{self.event.currentData()}|f1a1c1o1"
        game = D.BEST_DESIGNS.get(key)
        match = ""
        if game:
            same = all(best[k] == game[k] for k in ("orbit", "rocket", "parts", "fuel", "propellantKg"))
            match = "和網頁遊戲內建的理論最佳表完全相同。" if same else "和網頁遊戲內建的理論最佳表不同，請檢查兩邊的數值是否同步。"

        # 估算「不篩選、每個可發射設計都跑 800 次」要多久
        per_run = measure_run_seconds(self._design_from_summary(best))
        naive = s[0]["launchable"] * D.EV_SIMULATION_RUNS * per_run
        simulated = sum(st["input"] * runs for st, runs in zip(s[1:], (D.SEARCH_QUICK_RUNS, D.EV_SIMULATION_RUNS)))
        full = s[0]["launchable"] * D.EV_SIMULATION_RUNS
        self.note.setText(
            f"{match}三階段篩選總共只跑了 {simulated:,} 次模擬；若每個可發射設計都跑 {D.EV_SIMULATION_RUNS} 次，"
            f"需要 {full:,} 次，約 {naive / 3600:.1f} 小時（單次模擬實測 {per_run * 1000:.2f} 毫秒）。"
            f"計算量減少 {1 - simulated / full:.2%}。")

        self.table.setRowCount(len(stats.get("ranking", [])))
        for row, r in enumerate(stats.get("ranking", [])):
            parts = "／".join(L.tier_name(k, r["parts"][k]) for k in D.SUBSYSTEM_KEYS)
            cells = [f"{r['ev']:.2%}", L.ORBITS[r["orbit"]], L.ROCKETS[r["rocket"]], parts,
                     f"{L.FUELS[r['fuel']]} {r['propellantKg']} kg", f"${r['costM']}M / ${r['budgetM']}M"]
            for col, text in enumerate(cells):
                self.table.setItem(row, col, QTableWidgetItem(text))
        self.table.resizeColumnsToContents()

    def _design_from_summary(self, s):
        from space_model.mission import make_design, payload_options_for
        objective = D.OBJECTIVE_BY_ID[self.objective.currentData()]
        parts = {k: next(o for o in (payload_options_for(objective) if k == "payload" else D.SUBSYSTEMS[k]) if o["id"] == v)
                 for k, v in s["parts"].items()}
        return make_design(objective, D.ORBIT_BY_ID[s["orbit"]], D.ROCKET_BY_ID[s["rocket"]], parts,
                           D.FUEL_BY_ID[s["fuel"]], s["propellantKg"], D.EVENT_BY_ID[self.event.currentData()])
