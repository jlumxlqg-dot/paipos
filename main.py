"""程序入口。"""
import logging
import sys
from pathlib import Path

from PyQt5 import QtWidgets

BASE_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE_DIR))

from app import backup, db
from app.ui.login import LoginDialog
from app.ui.main_window import MainWindow


def setup_logging():
    log_dir = BASE_DIR / "data"
    log_dir.mkdir(exist_ok=True)
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        handlers=[
            logging.FileHandler(log_dir / "app.log", encoding="utf-8"),
            logging.StreamHandler(sys.stdout),
        ],
    )


def main():
    setup_logging()
    db.init_db()
    backup.start_scheduler()

    app = QtWidgets.QApplication(sys.argv)
    app.setStyle("Fusion")

    while True:
        login = LoginDialog()
        if login.exec_() != QtWidgets.QDialog.Accepted:
            break
        win = MainWindow(login.user)
        win.show()
        app.exec_()
        # 主窗口关闭后回到登录


if __name__ == "__main__":
    main()
