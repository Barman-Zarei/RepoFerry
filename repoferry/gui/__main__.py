import sys

from repoferry import APP_NAME
from repoferry.qtcompat import QT_API
from repoferry.qtcompat.QtCore import Qt
from repoferry.qtcompat.QtWidgets import QApplication

from .app_state import AppState
from .main_window import MainWindow


def main():
    if QT_API == "PySide2":  # Qt 5 needs HiDPI opt-in before the app object exists
        QApplication.setAttribute(Qt.AA_EnableHighDpiScaling)
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME); app.setOrganizationName(APP_NAME)
    state = AppState()
    win = MainWindow(state)
    win.show()
    state.load_saved_accounts()
    sys.exit(app.exec_() if hasattr(app, "exec_") else app.exec())


if __name__ == "__main__":
    main()
