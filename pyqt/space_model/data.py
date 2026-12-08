"""遊戲的平衡數值。由 pyqt/export_data.py 從網頁遊戲的 js/data.js 匯出成 game_data.json，這裡負責讀進來。

資料結構沿用 JavaScript 的形狀（dict 與 list，鍵名也一樣），
所以 Python 版的程式碼可以和 js/mission.js、js/operations.js 一行一行對照。
"""

import json
import math
import os

_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "game_data.json")


def _restore_infinity(value):
    """JSON 不支援 Infinity，匯出時存成字串 "Infinity"，這裡還原成 math.inf。"""
    if value == "Infinity":
        return math.inf
    if isinstance(value, dict):
        return {k: _restore_infinity(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_restore_infinity(v) for v in value]
    return value


with open(_PATH, encoding="utf-8") as _f:
    _DATA = _restore_infinity(json.load(_f))

globals().update(_DATA)  # 讓 ORBITS、ROCKETS…… 直接成為這個模組的常數

# 常用的查表：用 id 找物件，O(1)
ORBIT_BY_ID = {o["id"]: o for o in ORBITS}
ROCKET_BY_ID = {r["id"]: r for r in ROCKETS}
FUEL_BY_ID = {f["id"]: f for f in FUELS}
OBJECTIVE_BY_ID = {o["id"]: o for o in MISSION_OBJECTIVES}
EVENT_BY_ID = {e["id"]: e for e in EVENTS}

# 自由遊玩：所有機制都開放（對應 getCampaignFeatures(null)）
FREE_PLAY_FEATURES = {"orbit": True, "fuel": True, "attitude": True, "computer": True,
                      "events": True, "operations": True, "forcedEventId": None}
