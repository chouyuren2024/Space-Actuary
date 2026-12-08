"""第 1 分頁：在 PyQt6 視窗裡執行完整的網頁遊戲。

QWebEngineView 是 Qt 內建的 Chromium 瀏覽器元件。遊戲用 file:// 直接開啟時，部分瀏覽器會擋掉
音樂載入，所以這裡在背景執行緒開一個只給本機用的小型 HTTP 伺服器（綁 127.0.0.1、隨機埠號）來提供遊戲檔案。
"""

import functools
import http.server
import os
import threading

from PyQt6.QtCore import QUrl
from PyQt6.QtGui import QDesktopServices
from PyQt6.QtWebEngineCore import QWebEngineSettings
from PyQt6.QtWebEngineWidgets import QWebEngineView
from PyQt6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

GAME_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))


class _QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):  # 不要在終端機印每一個請求
        pass


def start_local_server():
    handler = functools.partial(_QuietHandler, directory=GAME_ROOT)
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)  # 埠號 0：讓系統挑一個沒在用的
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


class GameTab(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.server = start_local_server()
        self.url = QUrl(f"http://127.0.0.1:{self.server.server_address[1]}/index.html")

        self.view = QWebEngineView()
        settings = self.view.settings()
        # 遊戲的背景音樂要等玩家點過畫面才播，這裡放寬自動播放限制
        settings.setAttribute(QWebEngineSettings.WebAttribute.PlaybackRequiresUserGesture, False)
        self.view.load(self.url)

        reload_btn = QPushButton("重新載入")
        reload_btn.clicked.connect(self.view.reload)
        browser_btn = QPushButton("用瀏覽器開啟")
        browser_btn.clicked.connect(lambda: QDesktopServices.openUrl(self.url))
        info = QLabel(f"遊戲本體（HTML / CSS / JavaScript）由內建伺服器提供：{self.url.toString()}")
        info.setObjectName("hint")

        bar = QHBoxLayout()
        bar.addWidget(info, 1)
        bar.addWidget(reload_btn)
        bar.addWidget(browser_btn)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(6, 6, 6, 6)
        layout.addLayout(bar)
        layout.addWidget(self.view, 1)

    def shutdown(self):
        self.server.shutdown()
