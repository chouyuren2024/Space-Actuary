"""把網頁遊戲的平衡數值（js/data.js 等）匯出成 game_data.json，給 Python 版的任務模型使用。

做法：用 PyQt6 內建的瀏覽器引擎（QWebEnginePage）在背景載入遊戲的 JavaScript，
直接讀出裡面的常數，再寫成 JSON。這樣 Python 版不必手抄一份數值，遊戲改了平衡只要重跑一次：

    py pyqt/export_data.py
"""

import json
import os
import sys

from PyQt6.QtCore import QUrl
from PyQt6.QtWebEngineCore import QWebEnginePage
from PyQt6.QtWidgets import QApplication

HERE = os.path.dirname(os.path.abspath(__file__))
JS_DIR = os.path.join(HERE, "..", "js")
OUT = os.path.join(HERE, "game_data.json")

# 遊戲的這幾支檔案只有常數和函式定義，可以單獨載入，不需要畫面
GAME_SCRIPTS = ["data.js", "mission.js", "operations.js", "scoring.js", "bestdesigns.js"]

# 要匯出的常數（名稱和 JavaScript 裡完全相同）
EXPORT_NAMES = [
    "G0", "VISIBLE_WAVELENGTH_M", "ORBITS", "ROCKETS", "BUS_CORE",
    "EARTH_RADIUS_KM_FOR_FIELD", "MAGNETORQUER_REFERENCE_ALTITUDE_KM", "UNCONTROLLED_POINTING_DEG",
    "GRADE_RELIABILITY_LEO_5YR", "GRADE_REFERENCE_YEARS", "DEPLOY_MECHANISM_RELIABILITY",
    "SUBSYSTEMS", "PAYLOADS", "SUBSYSTEM_KEYS", "TIER_IDS", "FUELS",
    "TOXIC_HANDLING_COST_M", "PROPELLANT_MAX_KG", "PROPELLANT_STEP_KG", "AUTO_PROPELLANT_MARGIN",
    "ELECTRIC_TRANSFER_DV_FACTOR", "ELECTRIC_TRANSFER_YEARS", "ELECTRIC_MIN_POWER_FRACTION",
    "RADIATION_BELT_FACTOR", "LIFTOFF_SHARE_OF_LAUNCH_FAILURE", "MISSION_OBJECTIVES", "CAMPAIGN_PASS_VALUE",
    "EXTENDED_MISSION_COST_PER_YEAR_M", "EXTENSION_MAX_FRACTION", "RECOVERABLE_ANOMALY_SHARE",
    "OPS_EVENT_RATE_PER_YEAR", "EV_SIMULATION_RUNS", "EV_SIMULATION_SEED",
    "COMPONENT_ANOMALIES", "TORQUER_ANOMALY", "OPS_EVENTS", "EVENTS",
    "SEARCH_PROPELLANT_FACTORS", "SEARCH_ANALYTIC_POOL", "SEARCH_QUICK_RUNS", "SEARCH_FINALISTS",
    "BEST_DESIGNS",
]


def page_html():
    scripts = "".join(f'<script src="{name}"></script>' for name in GAME_SCRIPTS)
    return f"<!DOCTYPE html><html><head><meta charset='utf-8'>{scripts}</head><body></body></html>"


def run_in_game(js_expression, on_result):
    """在載入遊戲 JavaScript 的背景頁面裡執行一段程式，把字串結果交給 on_result。"""
    page = QWebEnginePage()

    def loaded(ok):
        if not ok:
            on_result(None)
            return
        page.runJavaScript(js_expression, on_result)

    page.loadFinished.connect(loaded)
    page.setHtml(page_html(), QUrl.fromLocalFile(os.path.abspath(JS_DIR) + os.sep))
    return page  # 呼叫端要保留參考，否則頁面會被回收


def main():
    app = QApplication(sys.argv)
    # JSON 不支援 Infinity，先換成字串，Python 讀回來時再還原成 math.inf
    expr = (
        "JSON.stringify({" + ",".join(f"{n}: {n}" for n in EXPORT_NAMES) + "},"
        " (k, v) => (v === Infinity ? 'Infinity' : v))"
    )

    def done(text):
        if not text:
            print("匯出失敗：無法載入遊戲的 JavaScript", file=sys.stderr)
            app.exit(1)
            return
        data = json.loads(text)
        with open(OUT, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=1)
        print(f"已匯出 {len(data)} 組常數 → {os.path.relpath(OUT)}")
        app.quit()

    _page = run_in_game(expr, done)
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
