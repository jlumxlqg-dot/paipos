"""桌台网格视图。点击空闲桌 → 开台对话框；点击已开台 → 进入点菜界面。"""
from PyQt5 import QtCore, QtGui, QtWidgets

from .. import services
from .order_view import OrderView


class TableButton(QtWidgets.QPushButton):
    def __init__(self, table: dict):
        super().__init__()
        self.table = table
        self.setFixedSize(110, 90)
        self.refresh()

    def refresh(self):
        t = self.table
        if t["status"] == "open":
            self.setStyleSheet(
                "background:#f59e0b;color:white;font-weight:bold;border-radius:8px;"
                "font-size:14pt;")
            label = f"{t['table_no']}\n占用中"
        else:
            self.setStyleSheet(
                "background:#e5e7eb;color:#111;border-radius:8px;font-size:14pt;")
            label = f"{t['table_no']}\n空闲"
        self.setText(label)


class OpenTableDialog(QtWidgets.QDialog):
    def __init__(self, table_no: str, parent=None):
        super().__init__(parent)
        self.setWindowTitle(f"开台 - {table_no}")
        layout = QtWidgets.QFormLayout(self)
        self.people_input = QtWidgets.QSpinBox()
        self.people_input.setRange(1, 50)
        self.people_input.setValue(2)
        layout.addRow("就餐人数", self.people_input)
        info = QtWidgets.QLabel("将按规则自动添加小料/餐具/生菜")
        info.setStyleSheet("color:#666;")
        layout.addRow(info)
        btns = QtWidgets.QDialogButtonBox(
            QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel)
        btns.accepted.connect(self.accept)
        btns.rejected.connect(self.reject)
        layout.addRow(btns)


class TablesView(QtWidgets.QWidget):
    def __init__(self, current_user: dict, parent=None):
        super().__init__(parent)
        self.current_user = current_user
        self.buttons = []

        v = QtWidgets.QVBoxLayout(self)
        toolbar = QtWidgets.QHBoxLayout()
        title = QtWidgets.QLabel("桌台总览")
        title.setStyleSheet("font-size:18pt;font-weight:bold;")
        refresh_btn = QtWidgets.QPushButton("刷新")
        refresh_btn.clicked.connect(self.reload)
        toolbar.addWidget(title)
        toolbar.addStretch(1)
        toolbar.addWidget(refresh_btn)
        v.addLayout(toolbar)

        self.grid = QtWidgets.QGridLayout()
        self.grid.setSpacing(10)
        container = QtWidgets.QWidget()
        container.setLayout(self.grid)
        scroll = QtWidgets.QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(container)
        v.addWidget(scroll, 1)

        self.timer = QtCore.QTimer(self)
        self.timer.timeout.connect(self.reload)
        self.timer.start(5000)

        self.reload()

    def reload(self):
        # 清空
        while self.grid.count():
            item = self.grid.takeAt(0)
            w = item.widget()
            if w:
                w.deleteLater()
        self.buttons.clear()
        tables = services.list_tables()
        cols = 6
        for idx, t in enumerate(tables):
            btn = TableButton(t)
            btn.clicked.connect(lambda _, tbl=t: self.on_click(tbl))
            self.grid.addWidget(btn, idx // cols, idx % cols)
            self.buttons.append(btn)

    def on_click(self, table: dict):
        table = services.get_table(table["id"])  # 取最新
        if table["status"] == "idle":
            dlg = OpenTableDialog(table["table_no"], self)
            if dlg.exec_() != QtWidgets.QDialog.Accepted:
                return
            people = dlg.people_input.value()
            order_id = services.open_table(
                table["id"], people, self.current_user["username"], source="pos")
        else:
            order_id = table["current_order_id"]
        # 打开点菜窗口
        view = OrderView(order_id, self.current_user, self)
        view.show()
        view.closed.connect(self.reload)
