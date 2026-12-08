"""正確性驗證：Python 版任務模型和網頁遊戲的 JavaScript 版，算出來的結果必須一致。

做法：用 PyQt6 的瀏覽器引擎在背景執行遊戲原本的 JavaScript，對同一批隨機設計各算一次，再逐項比對。
    py pyqt/verify.py            # 亂數產生器 + 40 個隨機設計
    py pyqt/verify.py --search   # 另外跑兩個情境的最佳設計搜尋，和遊戲內建的理論最佳表比對（約 1–2 分鐘）
"""

import json
import os
import random
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from PyQt6.QtWidgets import QApplication  # noqa: E402

from export_data import run_in_game  # noqa: E402
from space_model import data as D  # noqa: E402
from space_model.mission import analyze_design, make_design, payload_options_for  # noqa: E402
from space_model.rng import make_rng  # noqa: E402
from space_model.search import search_best_design  # noqa: E402
from space_model.timeline import compute_expected_value  # noqa: E402

TOLERANCE = 1e-9
MC_RUNS = 200


def random_specs(n, seed=7):
    """用 id 描述的隨機設計（兩邊各自用 id 組出設計物件）。"""
    r = random.Random(seed)
    specs = []
    for _ in range(n):
        objective = r.choice(D.MISSION_OBJECTIVES)
        specs.append({
            "objective": objective["id"],
            "orbit": r.choice(D.ORBITS)["id"],
            "event": r.choice(D.EVENTS)["id"],
            "rocket": r.choice(D.ROCKETS)["id"],
            "parts": {k: r.choice(payload_options_for(objective) if k == "payload" else D.SUBSYSTEMS[k])["id"]
                      for k in D.SUBSYSTEM_KEYS},
            "fuel": r.choice(D.FUELS)["id"],
            "propellantScale": r.choice([0.5, 1, 1.5]),
        })
    return specs


def build_design(spec):
    objective = D.OBJECTIVE_BY_ID[spec["objective"]]
    parts = {k: next(o for o in (payload_options_for(objective) if k == "payload" else D.SUBSYSTEMS[k]) if o["id"] == v)
             for k, v in spec["parts"].items()}
    design = make_design(objective, D.ORBIT_BY_ID[spec["orbit"]], D.ROCKET_BY_ID[spec["rocket"]], parts,
                         D.FUEL_BY_ID[spec["fuel"]], None, D.EVENT_BY_ID[spec["event"]])
    design["propellantKg"] = round(design["propellantKg"] * spec["propellantScale"] / 5) * 5
    return design


JS_EVAL = """
(() => {
  const specs = %s;
  const features = getCampaignFeatures(null);
  const rng = makeRng(EV_SIMULATION_SEED);
  const rngHead = Array.from({ length: 10 }, () => rng());
  const results = specs.map((s) => {
    const objective = MISSION_OBJECTIVES.find((o) => o.id === s.objective);
    const orbit = ORBITS.find((o) => o.id === s.orbit);
    const event = EVENTS.find((e) => e.id === s.event);
    const pick = (k, id) => (k === "payload" ? payloadOptionsFor(objective) : SUBSYSTEMS[k]).find((o) => o.id === id);
    const parts = Object.fromEntries(Object.entries(s.parts).map(([k, id]) => [k, pick(k, id)]));
    const design = { objective, orbit, event, rocket: ROCKETS.find((r) => r.id === s.rocket), parts,
      fuel: FUELS.find((f) => f.id === s.fuel), propellantKg: s.propellantKg,
      budgetM: missionBudgetM(objective, orbit) + ((event.effect && event.effect.budgetDeltaM) || 0) };
    const a = analyzeDesign(design);
    return { costM: a.costM, wetKg: a.wetKg, complete: a.complete, blocked: isLaunchBlocked(a),
             analytic: a.expectedValue === undefined ? null : a.expectedValue,
             mc: computeExpectedValue(design, features, a, %d) };
  });
  return JSON.stringify({ rngHead, results });
})()
"""


def main():
    app = QApplication(sys.argv)
    specs = random_specs(40)
    designs = [build_design(s) for s in specs]
    for s, d in zip(specs, designs):
        s["propellantKg"] = d["propellantKg"]

    def compare(text):
        js = json.loads(text)
        failures = 0

        rng = make_rng(D.EV_SIMULATION_SEED)
        py_head = [rng() for _ in range(10)]
        ok = py_head == js["rngHead"]
        failures += not ok
        print(f"[{'OK' if ok else 'NG'}] mulberry32 前 10 個亂數完全相同")

        t0 = time.perf_counter()
        for i, (design, ref) in enumerate(zip(designs, js["results"])):
            a = analyze_design(design)
            mc = compute_expected_value(design, D.FREE_PLAY_FEATURES, a, MC_RUNS)
            analytic = a.get("expectedValue")
            checks = [abs(a["costM"] - ref["costM"]) < TOLERANCE,
                      abs(a["wetKg"] - ref["wetKg"]) < TOLERANCE,
                      a["complete"] == ref["complete"],
                      (analytic is None and ref["analytic"] is None) or abs((analytic or 0) - (ref["analytic"] or 0)) < TOLERANCE,
                      abs(mc - ref["mc"]) < TOLERANCE]
            if not all(checks):
                failures += 1
                print(f"[NG] 設計 {i}: Python {a['costM']:.3f} / {mc:.6f}  vs  JS {ref['costM']:.3f} / {ref['mc']:.6f}")
        print(f"[{'OK' if failures == 0 else 'NG'}] 40 個隨機設計的成本、質量、解析期望值、"
              f"蒙地卡羅期望值（{MC_RUNS} 次）全部一致（Python 計算 {time.perf_counter() - t0:.1f} 秒）")

        if "--search" in sys.argv:
            for key in ("ionosphere|nominal|f1a1c1o1", "imaging|nominal|f1a1c1o1"):
                obj_id, ev_id, _ = key.split("|")
                t1 = time.perf_counter()
                best, _stats = search_best_design(D.OBJECTIVE_BY_ID[obj_id], D.EVENT_BY_ID[ev_id], D.FREE_PLAY_FEATURES)
                ref = D.BEST_DESIGNS[key]
                same = {k: best[k] for k in ("orbit", "rocket", "parts", "fuel", "propellantKg")} == \
                       {k: ref[k] for k in ("orbit", "rocket", "parts", "fuel", "propellantKg")} and abs(best["ev"] - ref["ev"]) < TOLERANCE
                failures += not same
                print(f"[{'OK' if same else 'NG'}] {key} 最佳設計和遊戲內建表相同"
                      f"（期望值 {best['ev']:.4f}，搜尋 {time.perf_counter() - t1:.0f} 秒）")

        print("全部通過" if failures == 0 else f"有 {failures} 項不一致")
        app.exit(0 if failures == 0 else 1)

    _page = run_in_game(JS_EVAL % (json.dumps(specs), MC_RUNS), compare)
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
