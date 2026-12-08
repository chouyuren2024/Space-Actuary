"""任務模型：把一組衛星設計換算成工程預算、任務價值與成功機率（移植自 js/mission.js）。

設計（design）是一個 dict：
    objective, orbit, event, budgetM, rocket, parts{power, comm, payload, attitude, structure, computer},
    fuel, propellantKg
零件、火箭等都直接放 data.py 裡的 dict 物件本身，所以可以用 `is` 比較「是不是同一個選項」。
"""

import math

from . import data as D


def js_round(x):
    """JavaScript 的 Math.round（.5 一律進位）。Python 的 round() 是「銀行家捨入」，結果會不同。"""
    return math.floor(x + 0.5)


def rocket_reliability(rocket):
    # 拉普拉斯接續法則：(成功次數 + 1) / (發射次數 + 2)
    return (rocket["successes"] + 1) / (rocket["flights"] + 2)


def grade_hazard_per_year(grade):
    # 「LEO 5 年仍正常的機率」換算成每年的故障率（指數分布）
    return -math.log(D.GRADE_RELIABILITY_LEO_5YR[grade]) / D.GRADE_REFERENCE_YEARS


def payload_options_for(objective):
    return D.PAYLOADS[objective["payloadKind"]]


def default_fuel_for_orbit(orbit_id):
    return D.FUEL_BY_ID["biprop" if orbit_id == "geo" else "hydrazine"]


def default_attitude():
    return next(a for a in D.SUBSYSTEMS["attitude"] if a["id"] == "standard")


def default_computer():
    return next(c for c in D.SUBSYSTEMS["computer"] if c["id"] == "standard")


def mission_budget_m(objective, orbit):
    return objective["budgetM"][orbit["id"]]


def event_effect(design):
    return (design["event"] or {}).get("effect", {}) if design.get("event") else {}


def is_option_available(event, key, option):
    effect = (event or {}).get("effect", {}) if event else {}
    if key == "rocket":
        return option["id"] not in effect.get("bannedRockets", [])
    if option["id"] in effect.get("bannedTiers", []):
        return False
    if key == "payload" and effect.get("requiredPayloadTier") and option["id"] != effect["requiredPayloadTier"]:
        return False
    return True


# ---------- 電力、成本、質量 ----------

def design_power_load_w(design):
    p = design["parts"]
    total = D.BUS_CORE["powerW"]
    for key in ("payload", "comm", "attitude", "computer"):
        if p.get(key):
            total += p[key]["powerW"]
    return total


def power_system_spec(design):
    """太陽能板依用電需求定大小；機身貼附式有額定功率上限。"""
    tech = design["parts"].get("power")
    if not tech or not design.get("orbit"):
        return None
    fuel = design.get("fuel")
    need_w = design_power_load_w(design) + (fuel["powerW"] if fuel and fuel["electric"] else 0)
    required_w = math.ceil(need_w / design["orbit"]["sunlightFactor"] / 10) * 10
    rated_w = min(required_w, tech["maxRatedW"])
    return {
        "ratedW": rated_w,
        "requiredW": required_w,
        "capped": required_w > tech["maxRatedW"],
        "massKg": tech["baseMassKg"] + rated_w / tech["wPerKg"],
        "costM": js_round((tech["baseCostM"] + (rated_w / 1000) * tech["costPerKwM"]) * 10) / 10,
    }


def design_cost_m(design):
    cost = D.BUS_CORE["costM"]
    if design.get("rocket"):
        cost += design["rocket"]["costM"]
    for key in D.SUBSYSTEM_KEYS:
        if key == "power":
            spec = power_system_spec(design)
            if spec:
                cost += spec["costM"]
        elif design["parts"].get(key):
            cost += design["parts"][key]["costM"]
    fuel = design.get("fuel")
    if fuel:
        cost += fuel["costM"]
        if fuel["toxic"]:
            cost += D.TOXIC_HANDLING_COST_M
    return cost


def design_dry_mass_kg(design):
    mass = D.BUS_CORE["massKg"]
    for key in ("comm", "payload", "attitude", "computer"):
        if design["parts"].get(key):
            mass += design["parts"][key]["massKg"]
    spec = power_system_spec(design)
    if spec:
        mass += spec["massKg"]
    if design.get("fuel"):
        mass += design["fuel"]["dryMassKg"]
    structure = design["parts"].get("structure")
    mass *= 1 + (structure["massFraction"] if structure else 0)
    mass *= event_effect(design).get("dryMassMultiplier", 1)
    return mass


def launch_capacity_kg(design):
    if not design.get("rocket") or not design.get("orbit"):
        return 0
    return design["rocket"]["capacityKg"][design["orbit"]["capacityKey"]]


# ---------- 推進：火箭方程式 ----------

def delta_v_km_s(isp, wet_kg, dry_kg):
    """齊奧爾科夫斯基火箭方程式：Δv = Isp × g₀ × ln(濕質量 ÷ 乾質量)。"""
    if dry_kg <= 0 or wet_kg <= dry_kg:
        return 0
    return (isp * D.G0 * math.log(wet_kg / dry_kg)) / 1000


def required_delta_v(design):
    orbit = design["orbit"]
    fuel = design.get("fuel")
    electric = bool(fuel and fuel["electric"])
    rocket = design.get("rocket")
    transfer_extra = rocket.get("geoTransferExtraDvKmS", 0) if orbit["id"] == "geo" and rocket else 0
    insert = (orbit["dvInsertKmS"] + transfer_extra) * (D.ELECTRIC_TRANSFER_DV_FACTOR if electric else 1)
    extra = event_effect(design).get("leoExtraDvKmS", 0) if orbit["id"] == "leo" else 0
    ops = orbit["dvOpsKmS"] + extra
    return {"insert": insert, "ops": ops, "total": insert + ops}


def auto_propellant_kg(design):
    """反解火箭方程式：要達到所需 Δv（加 10% 餘量）需要多少推進劑。"""
    if not design.get("fuel") or not design.get("orbit"):
        return 0
    dry = design_dry_mass_kg(design)
    target = required_delta_v(design)["total"] * (1 + D.AUTO_PROPELLANT_MARGIN)
    ratio = math.exp((target * 1000) / (design["fuel"]["isp"] * D.G0))
    kg = dry * (ratio - 1)
    step = D.PROPELLANT_STEP_KG
    return min(D.PROPELLANT_MAX_KG, math.ceil(kg / step) * step)


# ---------- 指向與解析度 ----------

def magnetic_field_weakening(altitude_km):
    # 地磁強度 ∝ 1/r³
    r = D.EARTH_RADIUS_KM_FOR_FIELD + altitude_km
    r0 = D.EARTH_RADIUS_KM_FOR_FIELD + D.MAGNETORQUER_REFERENCE_ALTITUDE_KM
    return (r / r0) ** 3


def achieved_pointing_deg(attitude, orbit):
    if attitude.get("magnetic"):
        return attitude["pointingDeg"] * magnetic_field_weakening(orbit["altitudeKm"])
    return attitude["pointingDeg"]


def ground_sample_distance_m(aperture_m, altitude_km):
    # 繞射極限：解析度 ≈ 1.22 × 波長 × 高度 ÷ 口徑
    return (1.22 * D.VISIBLE_WAVELENGTH_M * altitude_km * 1000) / aperture_m


# ---------- 設計分析 ----------

def is_design_complete(design):
    return bool(
        design.get("objective") and design.get("orbit") and design.get("rocket") and design.get("fuel")
        and all(design["parts"].get(k) for k in D.SUBSYSTEM_KEYS)
    )


def uses_unavailable_option(design):
    event = design.get("event")
    if design.get("rocket") and not is_option_available(event, "rocket", design["rocket"]):
        return True
    return any(design["parts"].get(k) and not is_option_available(event, k, design["parts"][k]) for k in D.SUBSYSTEM_KEYS)


def is_launch_blocked(a):
    return (not a["complete"]) or a["overBudget"] or a["overMass"] or a["noCapacity"] or a["unavailable"]


def analyze_design(design):
    """把設計換算成預算、六個任務價值因子、可靠度，以及「解析公式」版的期望任務價值。"""
    effect = event_effect(design)
    cost_m = design_cost_m(design)
    dry_kg = design_dry_mass_kg(design)
    wet_kg = dry_kg + (design["propellantKg"] if design.get("fuel") else 0)
    capacity_kg = launch_capacity_kg(design)

    a = {
        "complete": is_design_complete(design),
        "costM": cost_m,
        "budgetM": design["budgetM"],
        "dryKg": dry_kg,
        "wetKg": wet_kg,
        "capacityKg": capacity_kg,
        "overBudget": cost_m > design["budgetM"],
        "overMass": bool(design.get("rocket")) and wet_kg > capacity_kg,
        "noCapacity": bool(design.get("rocket")) and capacity_kg <= 0,
        "unavailable": uses_unavailable_option(design),
    }
    if not design.get("orbit"):
        return a

    orbit = design["orbit"]
    parts = design["parts"]
    power, comm, payload = parts.get("power"), parts.get("comm"), parts.get("payload")
    attitude, structure, computer = parts.get("attitude"), parts.get("structure"), parts.get("computer")

    a["powerLoadW"] = design_power_load_w(design)
    a["powerSpec"] = power_system_spec(design)
    if attitude:
        a["pointingDeg"] = achieved_pointing_deg(attitude, orbit)
    a["powerAvailW"] = a["powerSpec"]["ratedW"] * orbit["sunlightFactor"] if power else 0

    fuel = design.get("fuel")
    if fuel:
        a["electricUnpowered"] = bool(power) and fuel["electric"] and a["powerAvailW"] < fuel["powerW"] * D.ELECTRIC_MIN_POWER_FRACTION
        a["dv"] = 0 if a["electricUnpowered"] else delta_v_km_s(fuel["isp"], wet_kg, dry_kg)
        a["dvRequired"] = required_delta_v(design)

    if payload and design["objective"]["payloadKind"] == "optical":
        a["gsdM"] = ground_sample_distance_m(payload["apertureM"], orbit["altitudeKm"])
    if payload and "dataGbitPerDay" in payload:
        a["dataGenGbit"] = payload["dataGbitPerDay"]
    if comm:
        contact = orbit["contactHoursPerDay"] * (effect.get("leoContactMultiplier", 1) if orbit["id"] == "leo" else 1)
        a["dataDownGbit"] = comm["rateMbps"][orbit["id"]] * contact * 3.6
    if computer:
        a["dataCapGbit"] = computer["dataGbitPerDay"]

    if not a["complete"]:
        return a

    objective = design["objective"]
    req = objective["requirement"]

    # 性能：沒達到需求時取平方根，代表價值隨差距逐漸下降
    if req["type"] == "throughput":
        performance = math.sqrt(min(1, payload["throughputGbps"] / req["gbps"]))
    elif req["type"] == "resolution":
        performance = math.sqrt(min(1, req["maxGsdM"] / a["gsdM"]))
    elif req["type"] == "quantities":
        performance = math.sqrt(min(1, payload["quantities"] / req["count"]))
    else:
        performance = math.sqrt(min(1, payload["bands"] / req["bands"]) * min(1, req["maxGsdM"] / a["gsdM"]))

    # 每天傳回地面的資料：下傳量和電腦處理量取較小者
    a["dataDeliveredGbit"] = min(a["dataDownGbit"], a["dataCapGbit"])
    delivery = min(1, a["dataDeliveredGbit"] / a["dataGenGbit"]) if "dataGenGbit" in a else 1
    power_factor = min(1, a["powerAvailW"] / a["powerLoadW"])
    pointing = 0 if a["pointingDeg"] >= D.UNCONTROLLED_POINTING_DEG else math.sqrt(min(1, objective["pointingDeg"] / a["pointingDeg"]))

    electric_transfer = orbit["id"] == "geo" and fuel["electric"]
    transfer_years = (D.ELECTRIC_TRANSFER_YEARS * max(1, fuel["powerW"] / max(a["powerAvailW"], 1))) if electric_transfer else 0

    dv_req = a["dvRequired"]
    stranded = dv_req["insert"] > 0 and a["dv"] < dv_req["insert"]
    dv_life_factor = max(0, min(1, (a["dv"] - dv_req["insert"]) / dv_req["ops"])) if dv_req["ops"] > 0 else 1
    delay_factor = (orbit["designLifeYears"] - transfer_years) / orbit["designLifeYears"]
    lifetime = 0 if stranded else dv_life_factor * delay_factor

    coverage = objective["coverage"][orbit["id"]]
    core_value = coverage * performance * delivery * power_factor * pointing
    value = core_value * lifetime

    # 可靠度：發射 × 展開 × 運作期存活（各零件故障率相加，指數分布）
    rocket_r = rocket_reliability(design["rocket"])
    launch = rocket_r * structure["launchSurvival"]
    deploy = D.DEPLOY_MECHANISM_RELIABILITY ** (power["deployables"] + comm["deployables"])

    power_hazard_mult = effect.get("geoPowerHazardMultiplier", 1) if orbit["id"] == "geo" else 1
    environment = orbit["radiationFactor"] * structure["radiationMultiplier"] * effect.get("radiationMultiplier", 1)
    hazard_breakdown = {
        "power": grade_hazard_per_year(power["grade"]) * power_hazard_mult * environment,
        "comm": grade_hazard_per_year(comm["grade"]) * environment,
        "payload": grade_hazard_per_year(payload["grade"]) * environment,
        "attitude": grade_hazard_per_year(attitude["grade"]) * environment,
        "propulsion": grade_hazard_per_year("qualified") * environment,
        "bus": grade_hazard_per_year(computer["grade"]) * environment,
    }
    hazard = sum(hazard_breakdown.values())

    belt_years = transfer_years * D.RADIATION_BELT_FACTOR
    life_years = orbit["designLifeYears"] * dv_life_factor
    survive_belts = math.exp(-hazard * belt_years)
    survive_life = math.exp(-hazard * life_years)
    impact_risk = structure["impactRisk"] if effect.get("impactCheck") else 0

    service_fraction = (survive_belts * (1 - survive_life)) / (hazard * life_years) if life_years > 0 else 0
    expected_fraction = service_fraction * (1 - impact_risk / 2)

    a.update({
        "factors": {"coverage": coverage, "performance": performance, "delivery": delivery,
                    "power": power_factor, "pointing": pointing, "lifetime": lifetime},
        "coreValue": core_value,
        "value": value,
        "stranded": stranded,
        "transferYears": transfer_years,
        "delayFactor": delay_factor,
        "dvLifeFactor": dv_life_factor,
        "reliability": {
            "rocket": rocket_r, "launch": launch, "deploy": deploy,
            "hazardPerYear": hazard, "hazardBreakdown": hazard_breakdown,
            "beltYears": belt_years, "lifeYears": life_years,
            "surviveBelts": survive_belts, "surviveLife": survive_life, "impactRisk": impact_risk,
        },
        "expectedFraction": expected_fraction,
        "expectedValue": 0 if stranded else launch * deploy * value * expected_fraction,
        "fullSuccess": 0 if stranded else launch * deploy * survive_belts * survive_life * (1 - impact_risk),
    })
    return a


def make_design(objective, orbit, rocket, parts, fuel, propellant_kg=None, event=None):
    """組出一個設計 dict；propellant_kg 省略時用「自動計算」的推進劑量。"""
    budget = mission_budget_m(objective, orbit) + ((event or {}).get("effect", {}).get("budgetDeltaM", 0) if event else 0)
    design = {"objective": objective, "orbit": orbit, "event": event, "budgetM": budget,
              "rocket": rocket, "parts": dict(parts), "fuel": fuel, "propellantKg": 0}
    design["propellantKg"] = auto_propellant_kg(design) if propellant_kg is None else propellant_kg
    return design
