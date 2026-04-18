from PyQt5 import QtCore, QtWidgets

from .. import __version__, printer
from .coupon_view import CouponView
from .menu_admin import MenuAdmin
from .settings_view import SettingsView
from .stats_view import StatsView
from .tables_view import TablesView


class MainWindow(QtWidgets.QMainWindow):
    def __init__(self, current_user: dict):
        super().__init__()
        self.current_user = current_user
        self.setWindowTitle(
            f"烤肉收银 v{__version__}  -  {current_user['username']}（{current_user['role']}）")
        self.resize(1280, 800)

        tabs = QtWidgets.QTabWidget()
        tabs.addTab(TablesView(current_user), "桌台收银")
        tabs.addTab(CouponView(current_user), "券码核销")
        if current_user["role"] == "admin":
            tabs.addTab(MenuAdmin(), "菜品管理")
        tabs.addTab(StatsView(), "数据统计")
        if current_user["role"] == "admin":
            tabs.addTab(SettingsView(current_user), "系统设置")
        self.setCentralWidget(tabs)

        # 工具栏
        tb = self.addToolBar("常用")
        tb.setMovable(False)
        a_drawer = tb.addAction("开钱箱")
        a_drawer.triggered.connect(self._open_drawer)
        a_logout = tb.addAction("注销")
        a_logout.triggered.connect(self._logout)

        # 状态栏
        self.statusBar().showMessage("系统就绪")
        self._clock_timer = QtCore.QTimer(self)
        self._clock_timer.timeout.connect(self._tick)
        self._clock_timer.start(1000)

    def _tick(self):
        from datetime import datetime
        self.statusBar().showMessage(
            f"  {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}   "
            f"操作员: {self.current_user['username']}")

    def _open_drawer(self):
        ok = printer.open_cash_drawer()
        if not ok:
            QtWidgets.QMessageBox.warning(self, "失败",
                                          "打开钱箱失败，请检查打印机是否正常")

    def _logout(self):
        if QtWidgets.QMessageBox.question(
                self, "注销", "退出当前账号？") == QtWidgets.QMessageBox.Yes:
            self.close()
