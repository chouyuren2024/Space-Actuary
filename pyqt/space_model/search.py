"""理論最佳設計搜尋（移植自 js/scoring.js 的 candidateDesigns / searchBestDesign）。

三階段篩選，避免對每個設計都跑昂貴的蒙地卡羅模擬：
  1. 窮舉所有設計（generator 逐一產生），用解析公式算期望值，留下前 SEARCH_ANALYTIC_POOL 名
  2. 每個候選跑 SEARCH_QUICK_RUNS 次蒙地卡羅，留下前 SEARCH_FINALISTS 名
  3. 決賽：每個跑正式的 EV_SIMULATION_RUNS 次，取最高者
"""

import heapq
import time

from . import data as D
from .mission import analyze_design, auto_propellant_kg, default_attitude, default_computer, \
    default_fuel_for_orbit, is_launch_blocked, js_round, mission_budget_m, payload_options_for
from .timeline import compute_expected_value


def candidate_designs(objective, event, features):
    """依序產生所有可能的設計（generator：一次只在記憶體裡放一個設計）。

    巢狀迴圈的順序和 JavaScript 版完全相同，所以同分時排序結果也一樣。
    """
    budget_delta = (event or {}).get("effect", {}).get("budgetDeltaM", 0) if event else 0
    for orbit in D.ORBITS:
        budget_m = mission_budget_m(objective, orbit) + budget_delta
        fuels = D.FUELS if features["fuel"] else [default_fuel_for_orbit(orbit["id"])]
        attitudes = D.SUBSYSTEMS["attitude"] if features["attitude"] else [default_attitude()]
        computers = D.SUBSYSTEMS["computer"] if features["computer"] else [default_computer()]
        for rocket in D.ROCKETS:
            for power in D.SUBSYSTEMS["power"]:
                for comm in D.SUBSYSTEMS["comm"]:
                    for payload in payload_options_for(objective):
                        for attitude in attitudes:
                            for structure in D.SUBSYSTEMS["structure"]:
                                for fuel in fuels:
                                    for computer in computers:
                                        parts = {"power": power, "comm": comm, "payload": payload, "attitude": attitude,
                                                 "structure": structure, "computer": computer}
                                        base = {"objective": objective, "orbit": orbit, "event": event, "budgetM": budget_m,
                                                "rocket": rocket, "parts": parts, "fuel": fuel, "propellantKg": 0}
                                        auto = auto_propellant_kg(base)
                                        if features["fuel"]:
                                            step = D.PROPELLANT_STEP_KG
                                            amounts = []
                                            for f in D.SEARCH_PROPELLANT_FACTORS:
                                                kg = min(D.PROPELLANT_MAX_KG, js_round((auto * f) / step) * step)
                                                if kg not in amounts:
                                                    amounts.append(kg)
                                        else:
                                            amounts = [auto]
                                        for kg in amounts:
                                            yield dict(base, propellantKg=kg)


def search_space_size(objective, features):
    """不展開就能算出的搜尋空間上限（推進劑量最多 8 種，實際會因為重複而少一點）。"""
    n = len(D.ORBITS) * len(D.ROCKETS) * len(D.SUBSYSTEMS["power"]) * len(D.SUBSYSTEMS["comm"])
    n *= len(payload_options_for(objective)) * len(D.SUBSYSTEMS["structure"])
    n *= len(D.SUBSYSTEMS["attitude"]) if features["attitude"] else 1
    n *= len(D.SUBSYSTEMS["computer"]) if features["computer"] else 1
    n *= len(D.FUELS) * len(D.SEARCH_PROPELLANT_FACTORS) if features["fuel"] else 1
    return n


def summarize_design(design, ev, analysis):
    return {
        "ev": ev,
        "orbit": design["orbit"]["id"],
        "rocket": design["rocket"]["id"],
        "parts": {k: design["parts"][k]["id"] for k in D.SUBSYSTEM_KEYS},
        "fuel": design["fuel"]["id"],
        "propellantKg": design["propellantKg"],
        "costM": js_round(analysis["costM"] * 10) / 10,
        "budgetM": design["budgetM"],
    }


def search_best_design(objective, event, features, progress=None, should_stop=None):
    """三階段搜尋。progress(stage, done, total) 回報進度；should_stop() 回傳 True 時提早結束。

    回傳 (best, stats)：best 是最佳設計摘要；stats 記錄每一階段的數量與耗時，給漏斗圖使用。
    """
    stats = {"space": search_space_size(objective, features), "stages": []}
    report = progress or (lambda *_: None)
    stop = should_stop or (lambda: False)

    # 第 1 階段：窮舉 + 解析公式
    t0 = time.perf_counter()
    total_hint = stats["space"]
    scored = []
    enumerated = 0
    for design in candidate_designs(objective, event, features):
        enumerated += 1
        if enumerated % 2000 == 0:
            report(1, enumerated, total_hint)
            if stop():
                return None, stats
        analysis = analyze_design(design)
        if is_launch_blocked(analysis):
            continue
        scored.append((analysis["expectedValue"], enumerated, design, analysis))
    # 用 heap 取前 K 名：O(N log K)，比整個排序 O(N log N) 快；enumerated 讓同分時保持原本順序
    pool = heapq.nlargest(D.SEARCH_ANALYTIC_POOL, scored, key=lambda s: (s[0], -s[1]))
    stats["stages"].append({"name": "解析公式篩選", "input": enumerated, "launchable": len(scored),
                            "output": len(pool), "seconds": time.perf_counter() - t0})
    if not pool:
        return None, stats

    if not features["operations"]:
        ev, _, design, analysis = pool[0]
        return summarize_design(design, ev, analysis), stats

    # 第 2 階段：少量蒙地卡羅
    t1 = time.perf_counter()
    quick = []
    for i, (_, order, design, analysis) in enumerate(pool):
        mc = compute_expected_value(design, features, analysis, D.SEARCH_QUICK_RUNS)
        quick.append((mc, order, design, analysis))
        report(2, i + 1, len(pool))
        if stop():
            return None, stats
    # JS 版用穩定排序（同分保持原順序），這裡用 (分數, -原順序) 排序達到同樣效果
    quick.sort(key=lambda s: (-s[0], s[1]))
    finalists = quick[:D.SEARCH_FINALISTS]
    stats["stages"].append({"name": f"快速模擬（每個 {D.SEARCH_QUICK_RUNS} 次）", "input": len(pool),
                            "output": len(finalists), "seconds": time.perf_counter() - t1})

    # 第 3 階段：正式蒙地卡羅
    t2 = time.perf_counter()
    best = None
    ranking = []
    for i, (_, _, design, analysis) in enumerate(finalists):
        ev = compute_expected_value(design, features, analysis)
        ranking.append(summarize_design(design, ev, analysis))
        if best is None or ev > best[0]:
            best = (ev, design, analysis)
        report(3, i + 1, len(finalists))
        if stop():
            return None, stats
    stats["stages"].append({"name": f"正式模擬（每個 {D.EV_SIMULATION_RUNS} 次）", "input": len(finalists),
                            "output": 1, "seconds": time.perf_counter() - t2})
    stats["ranking"] = sorted(ranking, key=lambda r: -r["ev"])
    return summarize_design(best[1], best[0], best[2]), stats
