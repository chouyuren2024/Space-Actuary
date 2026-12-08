# Space Actuary — PyQt6 版

計算機程式專題：把網頁遊戲的核心演算法（任務模型、蒙地卡羅模擬、理論最佳設計搜尋）用 Python 重新實作，並用 PyQt6 做成桌面程式。

## 執行

```bash
py -m pip install -r pyqt/requirements.txt
py pyqt/main.py
```

需要 Python 3.10 以上。

## 四個分頁

| 分頁 | 內容 | 對應的演算法 |
|---|---|---|
| 遊戲 | 用 `QWebEngineView`（Qt 內建的 Chromium）執行完整的網頁遊戲；程式內建一個只給本機用的 HTTP 伺服器提供遊戲檔案 | — |
| 蒙地卡羅入門：估計 π | 在正方形裡隨機撒點，用落在四分之一圓內的比例估計 π，並畫出估計值與 95% 信賴區間如何隨點數收斂 | 蒙地卡羅法、誤差 ∝ 1/√n |
| 期望任務價值 | 選一個衛星設計，在背景執行緒跑 N 次任務時間軸，畫出累計平均的收斂圖和每次交付價值的分布 | 蒙地卡羅期望值、generator 時間軸、精算決策策略 |
| 最佳設計搜尋 | 窮舉所有設計組合，三階段篩選找出理論最佳解，以漏斗圖顯示每階段的數量與耗時 | 窮舉搜尋、heap 取前 K 名、兩階段蒙地卡羅 |

## 程式結構

```
pyqt/
  main.py             主視窗（QTabWidget）
  export_data.py      從網頁遊戲的 js/data.js 匯出平衡數值 → game_data.json
  verify.py           正確性驗證：Python 版和 JavaScript 版的計算結果逐項比對
  game_data.json      匯出的平衡數值（由 export_data.py 產生）
  space_model/        任務模型（純 Python，不依賴 PyQt6）
    data.py           讀取 game_data.json，建立 id → 物件的查表
    rng.py            mulberry32 偽隨機數產生器（和 JavaScript 版逐位相同）
    mission.py        設計分析：成本、質量、火箭方程式、六個任務價值因子、可靠度
    timeline.py       任務時間軸（generator）、精算決策策略、蒙地卡羅期望值
    search.py         三階段理論最佳設計搜尋
  ui/                 PyQt6 介面
    game_tab.py / pi_tab.py / ev_tab.py / search_tab.py   四個分頁
    charts.py         QPainter 自繪的折線圖、直方圖、漏斗圖
    theme.py          和遊戲相同的配色
```

## 和網頁遊戲保持一致

- **數值只有一份**：平衡數值來自網頁遊戲的 `js/data.js`。遊戲改了數值後執行 `py pyqt/export_data.py` 重新匯出即可，Python 版不手抄數值。
- **驗證**：`py pyqt/verify.py` 用 PyQt6 的瀏覽器引擎執行遊戲原本的 JavaScript，對 40 個隨機設計比對成本、質量、解析期望值和蒙地卡羅期望值；加上 `--search` 會再跑兩個情境的完整搜尋，和遊戲內建的理論最佳表比對。目前全部一致。
