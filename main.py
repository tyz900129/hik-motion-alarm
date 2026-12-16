# coding=utf-8
"""程序入口。"""
import sys

from PySide6.QtWidgets import QApplication

from app import config, db
from app.ui.main_window import MainWindow
from app.ui.theme import apply_theme


def main() -> int:
    config.ensure_dirs()
    db.init_db()

    app = QApplication(sys.argv)
    app.setApplicationName("海康移动侦测报警")
    apply_theme(app)

    window = MainWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())