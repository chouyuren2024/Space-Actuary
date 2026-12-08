"""Space Actuary — PyQt6 版主程式。

四個分頁：
  1. 遊戲：用 QWebEngineView 執行完整的網頁遊戲
  2. 蒙地卡羅入門：撒點估計 π
  3. 期望任務價值：單一設計的蒙地卡羅收斂與分布
  4. 最佳設計搜尋：三階段篩選漏斗

執行：py pyqt/main.py
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from PyQt6.QtGui import QIcon  # noqa: E402
from PyQt6.QtWidgets import QApplication, QMainWindow, QTabWidget  # noqa: E402

from ui.ev_tab import EvTab  # noqa: E402
from ui.game_tab import GAME_ROOT, GameTab  # noqa: E402
from ui.pi_tab import PiTab  # noqa: E402
from ui.search_tab import SearchTab  # noqa: E402
from ui.theme import STYLESHEET  # noqa: E402


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Space Actuary — 太空任務精算師（PyQt6）")
        self.setWindowIcon(QIcon(os.path.join(GAME_ROOT, "image", "icons", "mascot-orbit.png")))
        self.resize(1280, 860)

        self.game = GameTab()
        tabs = QTabWidget()
        tabs.addTab(self.game, "遊戲")
        tabs.addTab(PiTab(), "蒙地卡羅入門：估計 π")
        tabs.addTab(EvTab(), "期望任務價值")
        tabs.addTab(SearchTab(), "最佳設計搜尋")
        self.setCentralWidget(tabs)

    def closeEvent(self, event):
        self.game.shutdown()
        super().closeEvent(event)


def main():
    app = QApplication(sys.argv)
    app.setStyleSheet(STYLESHEET)
    window = MainWindow()
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
