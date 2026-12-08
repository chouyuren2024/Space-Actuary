"""和網頁遊戲同一套配色（css/style.css 的色彩變數）。"""

BG = "#0b0e2b"
BG_DEEP = "#070a24"
PANEL = "#141838"
LINE = "#262c63"
LINE_STRONG = "#3a4380"
TEXT = "#e8ecff"
TEXT_DIM = "#9aa3d1"
ACCENT = "#4fd1ff"
ACCENT_DEEP = "#1f7fb3"
GOLD = "#ffd166"
RED = "#ff5566"
GREEN = "#57e389"
ORANGE = "#ff9f43"

STYLESHEET = f"""
QWidget {{ background: {BG}; color: {TEXT}; font-family: "Segoe UI", "Microsoft JhengHei"; font-size: 13px; }}
QTabWidget::pane {{ border: 1px solid {LINE_STRONG}; }}
QTabBar::tab {{ background: {PANEL}; color: {TEXT_DIM}; padding: 8px 16px; border: 1px solid {LINE}; }}
QTabBar::tab:selected {{ color: {BG_DEEP}; background: {ACCENT}; }}
QGroupBox {{ border: 1px solid {LINE_STRONG}; margin-top: 14px; padding: 10px 8px 8px; }}
QGroupBox::title {{ subcontrol-origin: margin; left: 8px; color: {ACCENT}; }}
QPushButton {{ background: {PANEL}; border: 1px solid {ACCENT_DEEP}; padding: 7px 14px; color: {TEXT}; }}
QPushButton:hover {{ border-color: {ACCENT}; }}
QPushButton:disabled {{ color: {TEXT_DIM}; border-color: {LINE}; }}
QPushButton#primary {{ background: {ACCENT}; color: {BG_DEEP}; font-weight: bold; }}
QComboBox, QSpinBox {{ background: {BG_DEEP}; border: 1px solid {LINE_STRONG}; padding: 4px 6px; }}
QProgressBar {{ border: 1px solid {LINE_STRONG}; background: {BG_DEEP}; text-align: center; height: 18px; }}
QProgressBar::chunk {{ background: {ACCENT}; }}
QTableWidget {{ background: {BG_DEEP}; gridline-color: {LINE}; border: 1px solid {LINE_STRONG}; }}
QHeaderView::section {{ background: {PANEL}; color: {ACCENT}; border: none; padding: 4px; }}
QLabel#big {{ font-size: 22px; font-weight: bold; color: {ACCENT}; }}
QLabel#hint {{ color: {TEXT_DIM}; }}
"""
