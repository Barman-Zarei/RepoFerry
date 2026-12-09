DARK = dict(bg="#0f1115", panel="#161a22", card="#1b2029", border="#2a3140", text="#e8ebf2", muted="#a3adc2",
            accent="#3d6df2", accent_text="#ffffff", ok="#3ecf8e", warn="#f5b73d", err="#ff7b7b", sel="#243153")
LIGHT = dict(bg="#f4f6fa", panel="#ffffff", card="#ffffff", border="#d4dae8", text="#1a2030", muted="#505a70",
             accent="#2f5fe0", accent_text="#ffffff", ok="#157a50", warn="#8f5b00", err="#b42323", sel="#dce6ff")
PALETTES = {"dark": DARK, "light": LIGHT}


def palette(name):
    return PALETTES.get(name, DARK)


def stylesheet(name):
    p = palette(name)
    return f"""
* {{ font-family: "Inter","Segoe UI","Roboto","Helvetica Neue",Arial,sans-serif; font-size: 10pt; }}
QMainWindow, QDialog, QMessageBox {{ background: {p['bg']}; }}
QWidget {{ color: {p['text']}; }}
QStackedWidget, QScrollArea {{ background: {p['bg']}; border: none; }}
QFrame#card {{ background: {p['card']}; border: 1px solid {p['border']}; border-radius: 12px; }}
QListWidget#nav {{ background: {p['panel']}; border: none; border-right: 1px solid {p['border']}; padding: 10px; outline: 0; }}
QListWidget#nav::item {{ padding: 11px 14px; border-radius: 8px; margin: 2px 0; color: {p['muted']}; }}
QListWidget#nav::item:hover {{ background: {p['sel']}; }}
QListWidget#nav::item:selected {{ background: {p['sel']}; color: {p['text']}; font-weight: 600; }}
QPushButton {{ background: {p['card']}; border: 1px solid {p['border']}; border-radius: 8px; padding: 7px 14px; }}
QPushButton:hover {{ border-color: {p['accent']}; }}
QPushButton:disabled {{ color: {p['muted']}; border-color: {p['border']}; }}
QPushButton#primary {{ background: {p['accent']}; color: {p['accent_text']}; border: none; font-weight: 600; }}
QPushButton#primary:disabled {{ background: {p['border']}; color: {p['muted']}; }}
QPushButton#danger {{ color: {p['err']}; }}
QLineEdit, QComboBox, QSpinBox, QPlainTextEdit, QTextBrowser {{ background: {p['panel']}; border: 1px solid {p['border']};
  border-radius: 8px; padding: 6px 8px; selection-background-color: {p['accent']}; selection-color: {p['accent_text']}; }}
QLineEdit:focus, QComboBox:focus, QSpinBox:focus {{ border-color: {p['accent']}; }}
QComboBox QAbstractItemView {{ background: {p['panel']}; border: 1px solid {p['border']};
  selection-background-color: {p['sel']}; selection-color: {p['text']}; }}
QTableWidget {{ background: {p['panel']}; border: 1px solid {p['border']}; border-radius: 10px; gridline-color: transparent;
  alternate-background-color: {p['card']}; selection-background-color: {p['sel']}; selection-color: {p['text']}; }}
QHeaderView::section {{ background: {p['card']}; color: {p['muted']}; border: none; border-bottom: 1px solid {p['border']};
  padding: 8px; font-weight: 600; }}
QProgressBar {{ background: {p['panel']}; border: 1px solid {p['border']}; border-radius: 8px; text-align: center; min-height: 18px; }}
QProgressBar::chunk {{ background: {p['accent']}; border-radius: 7px; }}
QCheckBox {{ spacing: 8px; }}
QCheckBox::indicator {{ width: 16px; height: 16px; border-radius: 4px; border: 1px solid {p['muted']}; background: {p['panel']}; }}
QCheckBox::indicator:checked {{ background: {p['accent']}; border-color: {p['accent']}; }}
QGroupBox {{ border: 1px solid {p['border']}; border-radius: 12px; margin-top: 14px; padding: 16px 12px 12px 12px; background: {p['card']}; }}
QGroupBox::title {{ subcontrol-origin: margin; left: 14px; padding: 0 6px; color: {p['muted']}; font-weight: 600; }}
QLabel#h1 {{ font-size: 20pt; font-weight: 700; }}
QLabel#muted {{ color: {p['muted']}; }}
QLabel#stat {{ font-size: 22pt; font-weight: 700; }}
QLabel#error {{ color: {p['err']}; }}
QLabel#chip {{ background: {p['panel']}; border: 1px solid {p['border']}; border-radius: 12px; padding: 4px 12px; color: {p['muted']}; }}
QLabel#chip[active="true"] {{ background: {p['accent']}; border-color: {p['accent']}; color: {p['accent_text']}; font-weight: 600; }}
QLabel[support="full"] {{ color: {p['ok']}; font-weight: 600; }}
QLabel[support="partial"] {{ color: {p['warn']}; font-weight: 600; }}
QLabel[support="unsupported"] {{ color: {p['err']}; font-weight: 600; }}
QScrollBar:vertical {{ background: transparent; width: 10px; }}
QScrollBar::handle:vertical {{ background: {p['border']}; border-radius: 5px; min-height: 30px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; width: 0; }}
QToolTip {{ background: {p['card']}; color: {p['text']}; border: 1px solid {p['border']}; padding: 6px; }}
"""
