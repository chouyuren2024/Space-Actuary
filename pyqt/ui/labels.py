"""介面上顯示的中文名稱（遊戲裡用 id，這裡對照成看得懂的名字）。"""

OBJECTIVES = {
    "imaging": "高解析度影像", "climate": "全球氣候監測", "weather": "颱風即時追蹤",
    "comms": "通訊廣播", "ionosphere": "電離層探測",
}
ORBITS = {"leo": "低軌道 LEO", "geo": "地球同步軌道 GEO"}
ROCKETS = {"light": "Electron（輕型）", "pslv": "PSLV（中小型）", "medium": "Falcon 9（中型）", "heavy": "Falcon Heavy（重型）"}
TIERS = {"economy": "經濟", "standard": "標準", "premium": "高階"}
COMPUTER_TIERS = {"economy": "輕量商規", "standard": "大容量", "premium": "抗輻射"}
SUBSYSTEMS = {"power": "電力系統", "comm": "通訊系統", "payload": "酬載", "attitude": "姿態控制",
              "structure": "結構與屏蔽", "computer": "衛星電腦"}
FUELS = {"hydrazine": "聯胺", "af_m315e": "綠色推進劑 AF-M315E", "biprop": "雙組元 MMH/NTO",
         "hall": "霍爾推進器", "ion": "離子推進器"}
EVENTS = {
    "nominal": "一切正常", "solar_flare": "太陽粒子事件", "geomagnetic_storm": "地磁暴", "bad_weather": "雷雨延誤發射",
    "small_debris": "微小碎片密集", "orbital_congestion": "軌道碎片密集", "limited_ground_station": "地面站維修",
    "mass_growth": "質量增長", "budget_cut": "預算刪減", "export_control": "出口管制",
    "launch_manifest": "發射排程壅擠", "flagship": "國家旗艦計畫",
}
FACTORS = {"coverage": "覆蓋", "performance": "性能", "delivery": "資料下傳", "power": "電力",
           "pointing": "指向", "lifetime": "壽命"}


def tier_name(key, tier_id):
    return (COMPUTER_TIERS if key == "computer" else TIERS)[tier_id]
