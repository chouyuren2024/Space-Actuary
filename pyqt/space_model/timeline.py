"""任務時間軸與蒙地卡羅期望值（移植自 js/operations.js）。

missionTimeline 是一個 generator：每走到一個事件就 yield 出來。
- 網頁遊戲的動畫版：每個事件播一段動畫；遇到異常決策時等玩家選。
- 蒙地卡羅版（run_timeline_with_policy）：跳過動畫，決策交給「精算策略」自動選。
兩個版本共用同一套時間軸邏輯，所以玩家看到的機率和期望值計算完全一致。
"""

import math

from . import data as D
from .rng import make_rng


def sample_exp(rate, rng):
    """指數分布抽樣：下一次故障在多久之後發生（反函數法）。"""
    if rate <= 0:
        return math.inf
    return -math.log(1 - rng()) / rate


def pick_by_weight(entries, rng):
    """依權重抽一個：entries 是 [(key, weight), ...]。"""
    total = sum(w for _, w in entries)
    roll = rng() * total
    for key, w in entries:
        roll -= w
        if roll <= 0:
            return key
    return entries[-1][0]


def dv_per_service_year(orbit):
    return orbit["dvOpsKmS"] / orbit["designLifeYears"]


def component_anomaly(subsystem, design):
    if subsystem == "attitude" and design["parts"]["attitude"].get("magnetic"):
        return D.TORQUER_ANOMALY
    return D.COMPONENT_ANOMALIES[subsystem]


# ---------- 精算估計：每個選項預期還能交付多少任務價值 ----------

def fatal_hazard(analysis, features):
    share = 1 - D.RECOVERABLE_ANOMALY_SHARE if features["operations"] else 1
    return analysis["reliability"]["hazardPerYear"] * share


def expected_service_years(hazard, years):
    """指數存活下，未來 years 年內預期還能運作幾年：(1 − e^(−λt)) / λ。"""
    if years <= 0:
        return 0
    if hazard <= 0:
        return years
    return (1 - math.exp(-hazard * years)) / hazard


def estimate_remaining_value(ctx, state):
    design, features = ctx["design"], ctx["features"]
    life = design["orbit"]["designLifeYears"]
    hazard = fatal_hazard(ctx["analysis"], features)
    main_years = max(0, min(life, state["dvYears"]) - state["time"])
    value = ctx["baseRate"] * state["multiplier"] * expected_service_years(hazard, main_years)
    if features["operations"]:
        ext_years = min(state["reserveM"] / D.EXTENDED_MISSION_COST_PER_YEAR_M,
                        life * D.EXTENSION_MAX_FRACTION,
                        max(0, state["dvYears"] - life))
        value += ctx["baseRate"] * state["multiplier"] * math.exp(-hazard * main_years) * expected_service_years(hazard, ext_years)
    return min(value, max(0, ctx["valueCap"] - state["delivered"]))


def apply_effect(state, effect, time):
    nxt = dict(state)
    if effect.get("multiply"):
        nxt["multiplier"] *= effect["multiply"]
    if effect.get("lifeMultiply"):
        nxt["dvYears"] = time + (nxt["dvYears"] - time) * effect["lifeMultiply"]
    if effect.get("dvCostKmS"):
        nxt["dvYears"] -= effect["dvCostKmS"] / nxt["dvPerYear"]
    return nxt


def estimate_option(ctx, state, option):
    effect = option["effect"]
    after_cost = dict(state, reserveM=state["reserveM"] - option["costM"])

    if "successChance" in effect:
        ok = estimate_remaining_value(ctx, after_cost)
        fail = estimate_remaining_value(ctx, apply_effect(after_cost, effect["onFail"], state["time"]))
        return effect["successChance"] * ok + (1 - effect["successChance"]) * fail

    after = apply_effect(after_cost, effect, state["time"])
    value = estimate_remaining_value(ctx, after)
    if effect.get("fatalChance"):
        value *= 1 - effect["fatalChance"]
    if effect.get("lostYears"):
        value -= ctx["baseRate"] * state["multiplier"] * effect["lostYears"]
    if effect.get("anomalyChance"):
        worst_fix = min(estimate_option(ctx, after, o) for o in D.COMPONENT_ANOMALIES["power"]["options"])
        value -= effect["anomalyChance"] * (value - worst_fix)
    return value


def decision_options(ctx, state, options):
    return [{"option": o,
             "affordable": o["costM"] <= state["reserveM"] + 1e-9,
             "estimate": estimate_option(ctx, state, o)} for o in options]


def actuarial_choice(choices):
    """精算策略：在付得起的選項中，挑預期剩餘價值最高的（同分取先出現的）。"""
    best = -1
    for i, c in enumerate(choices):
        if c["affordable"] and (best < 0 or c["estimate"] > choices[best]["estimate"]):
            best = i
    return best


# ---------- 任務時間軸 ----------

def mission_timeline(analysis, design, features, rng):
    rel = analysis["reliability"]
    outcome = {"failedStageId": None, "cause": None, "serviceYears": 0, "extensionYears": 0,
               "deliveredValue": 0, "reserveLeftM": max(0, design["budgetM"] - analysis["costM"]),
               "decisions": []}
    state = None
    life = design["orbit"]["designLifeYears"]

    def fail(stage_id, cause):
        outcome["failedStageId"] = stage_id
        outcome["cause"] = cause
        if state:
            outcome["serviceYears"] = min(state["time"], life)
            outcome["extensionYears"] = max(0, state["time"] - life)
            outcome["reserveLeftM"] = state["reserveM"]
        return outcome

    def roll_stage(stage_id, odds, failure_cause):
        yield {"kind": "stageStart", "stageId": stage_id, "odds": odds}
        cause = failure_cause()
        yield {"kind": "stageRoll", "stageId": stage_id, "odds": odds, "passed": not cause}
        if cause:
            return cause
        yield {"kind": "stageEnd", "stageId": stage_id}
        return None

    rocket_failure = 1 - rel["rocket"]
    liftoff_failure = rocket_failure * D.LIFTOFF_SHARE_OF_LAUNCH_FAILURE
    ascent_rocket_pass = (1 - rocket_failure) / (1 - liftoff_failure)
    launch_survival = design["parts"]["structure"]["launchSurvival"]

    cause = yield from roll_stage("liftoff", 1 - liftoff_failure,
                                  lambda: "launch_vehicle" if rng() < liftoff_failure else None)
    if cause:
        return fail("liftoff", cause)

    def ascent_cause():
        if rng() > ascent_rocket_pass:
            return "launch_vehicle"
        if rng() > launch_survival:
            return "launch_loads"
        return None

    cause = yield from roll_stage("ascent", ascent_rocket_pass * launch_survival, ascent_cause)
    if cause:
        return fail("ascent", cause)

    def insertion_cause():
        if analysis["stranded"]:
            return "insufficient_dv"
        if rng() < 1 - rel["surviveBelts"]:
            return "radiation_belts"
        return None

    cause = yield from roll_stage("insertion", 0 if analysis["stranded"] else rel["surviveBelts"], insertion_cause)
    if cause:
        return fail("insertion", cause)

    mechanisms = ["array"] * design["parts"]["power"]["deployables"] + ["antenna"] * design["parts"]["comm"]["deployables"]

    def deploy_cause():
        for m in mechanisms:
            if rng() > D.DEPLOY_MECHANISM_RELIABILITY:
                return "deployment_" + m
        return None

    cause = yield from roll_stage("deployment", rel["deploy"], deploy_cause)
    if cause:
        return fail("deployment", cause)

    # 運作期
    ctx = {"analysis": analysis, "design": design, "features": features,
           "baseRate": (analysis["coreValue"] * analysis["delayFactor"]) / life,
           "valueCap": analysis["coreValue"] * analysis["delayFactor"]}
    dv_per_year = dv_per_service_year(design["orbit"])
    dv_req = analysis["dvRequired"]
    dv_years = max(0, (analysis["dv"] - dv_req["insert"]) / dv_per_year) if dv_per_year > 0 else math.inf
    state = {"time": 0, "multiplier": 1, "reserveM": outcome["reserveLeftM"], "dvYears": dv_years,
             "dvPerYear": dv_per_year, "delivered": 0}
    yield {"kind": "stageStart", "stageId": "operation", "valueCap": ctx["valueCap"], "designLife": life}

    hazards = list(rel["hazardBreakdown"].items())
    component_rate = rel["hazardPerYear"]
    ops_rate = D.OPS_EVENT_RATE_PER_YEAR[design["orbit"]["id"]] if features["operations"] else 0
    ops_events = [e for e in D.OPS_EVENTS if e["weight"][design["orbit"]["id"]] > 0]
    impact_time = rng() * life if rng() < rel["impactRisk"] else math.inf

    end = min(life, state["dvYears"])
    phase = "design"
    last_year_tick = 0

    def add_value(amount):
        state["delivered"] = max(0, min(ctx["valueCap"], state["delivered"] + amount))
        outcome["deliveredValue"] = state["delivered"]

    def accrue_to(target):
        nonlocal last_year_tick
        while state["time"] < target - 1e-12:
            next_tick = last_year_tick + 1
            step_end = min(target, next_tick)
            add_value(ctx["baseRate"] * state["multiplier"] * (step_end - state["time"]))
            state["time"] = step_end
            if step_end >= next_tick - 1e-9:
                last_year_tick = next_tick
                yield {"kind": "year", "year": last_year_tick, "phase": phase,
                       "delivered": state["delivered"], "multiplier": state["multiplier"]}

    def decide(source, options):
        nonlocal state, end
        choices = decision_options(ctx, state, options)
        index = yield {"kind": "decision", "source": source, "choices": choices, "reserveM": state["reserveM"],
                       "time": state["time"], "delivered": state["delivered"]}
        chosen = choices[index]["option"]
        state["reserveM"] -= chosen["costM"]
        record = {"source": source["id"], "option": chosen["id"], "succeeded": None}
        effect = chosen["effect"]

        if "successChance" in effect:
            record["succeeded"] = rng() < effect["successChance"]
            if not record["succeeded"]:
                state = apply_effect(state, effect["onFail"], state["time"])
        else:
            state = apply_effect(state, effect, state["time"])
        outcome["decisions"].append(record)
        yield {"kind": "decisionResult", "source": source, "option": chosen, "succeeded": record["succeeded"]}

        if effect.get("fatalChance") and rng() < effect["fatalChance"]:
            return "collision"
        if effect.get("lostYears"):
            add_value(-ctx["baseRate"] * state["multiplier"] * effect["lostYears"])
        if effect.get("anomalyChance") and rng() < effect["anomalyChance"]:
            return (yield from decide({"type": "component", "id": D.COMPONENT_ANOMALIES["power"]["id"], "subsystem": "power"},
                                      D.COMPONENT_ANOMALIES["power"]["options"]))
        end = min(life, state["dvYears"]) if phase == "design" else min(end, state["dvYears"])
        return None

    while True:
        total_rate = component_rate + ops_rate
        next_event = state["time"] + sample_exp(total_rate, rng)
        next_impact = impact_time if impact_time > state["time"] else math.inf

        if min(next_event, next_impact) >= end:
            yield from accrue_to(end)
            if phase == "design" and features["operations"] and end >= life - 1e-9:
                # 延長任務：只延長到補回損失的價值為止
                rate = ctx["baseRate"] * state["multiplier"]
                needed_years = (ctx["valueCap"] - state["delivered"]) / rate if rate > 0 else 0
                ext_years = min(state["reserveM"] / D.EXTENDED_MISSION_COST_PER_YEAR_M,
                                life * D.EXTENSION_MAX_FRACTION,
                                max(0, state["dvYears"] - life),
                                needed_years)
                if ext_years >= 0.25:
                    state["reserveM"] -= ext_years * D.EXTENDED_MISSION_COST_PER_YEAR_M
                    phase = "extension"
                    end = life + ext_years
                    yield {"kind": "extensionStart", "years": ext_years}
                    continue
            break

        if next_impact <= next_event:
            yield from accrue_to(next_impact)
            return fail("operation", "impact")

        yield from accrue_to(next_event)
        is_component = rng() * total_rate < component_rate

        if is_component:
            subsystem = pick_by_weight(hazards, rng)
            if not features["operations"] or rng() > D.RECOVERABLE_ANOMALY_SHARE:
                return fail("operation", "component_" + subsystem)
            anomaly = component_anomaly(subsystem, design)
            result = yield from decide({"type": "component", "id": anomaly["id"], "subsystem": subsystem}, anomaly["options"])
        else:
            orbit_id = design["orbit"]["id"]
            event_id = pick_by_weight([(e["id"], e["weight"][orbit_id]) for e in ops_events], rng)
            event = next(e for e in ops_events if e["id"] == event_id)
            result = yield from decide({"type": "ops", "id": event["id"]}, event["options"])
        if result == "collision":
            return fail("operation", "collision")

    outcome["serviceYears"] = min(state["time"], life)
    outcome["extensionYears"] = max(0, state["time"] - life)
    outcome["reserveLeftM"] = state["reserveM"]
    outcome["propellantDepleted"] = state["time"] < life - 1e-6
    return outcome


def run_timeline_with_policy(analysis, design, features, rng):
    """讓時間軸跑完：遇到決策就交給精算策略（對應 JS 的 runTimelineWithPolicy）。"""
    gen = mission_timeline(analysis, design, features, rng)
    try:
        event = next(gen)
        while True:
            reply = actuarial_choice(event["choices"]) if event["kind"] == "decision" else None
            event = gen.send(reply)
    except StopIteration as stop:
        return stop.value


def compute_expected_value(design, features, analysis, runs=None):
    """期望任務價值：沒有運作期決策時用解析公式；有的話用固定種子的蒙地卡羅模擬取平均。"""
    runs = D.EV_SIMULATION_RUNS if runs is None else runs
    if not analysis["complete"]:
        return 0
    if not features["operations"]:
        return analysis["expectedValue"]
    rng = make_rng(D.EV_SIMULATION_SEED)
    total = 0
    for _ in range(runs):
        total += run_timeline_with_policy(analysis, design, features, rng)["deliveredValue"]
    return total / runs


def monte_carlo_samples(design, features, analysis, runs, seed=None):
    """逐次回傳每一次模擬的交付價值，給「收斂圖」與「分布圖」使用（generator，不會一次占用大量記憶體）。"""
    rng = make_rng(D.EV_SIMULATION_SEED if seed is None else seed)
    for _ in range(runs):
        yield run_timeline_with_policy(analysis, design, features, rng)["deliveredValue"]
