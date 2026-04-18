"""券码核销窗口。
扫码枪默认表现为键盘输入，QLineEdit 自动接收。
"""
from PyQt5 import QtCore, QtWidgets

from .. import printer, services


class CouponView(QtWidgets.QWidget):
    def __init__(self, current_user: dict, parent=None):
        super().__init__(parent)
        self.current_user = current_user
        layout = QtWidgets.QFormLayout(self)

        self.platform = QtWidgets.QComboBox()
        self.platform.addItems(["meituan", "douyin", "other"])
        layout.addRow("平台", self.platform)

        self.table_combo = QtWidgets.QComboBox()
        self.reload_tables()
        layout.addRow("桌号", self.table_combo)

        self.code = QtWidgets.QLineEdit()
        self.code.setPlaceholderText("将扫码枪对准券码扫描，或手动输入")
        layout.addRow("券码", self.code)

        self.package = QtWidgets.QLineEdit()
        self.package.setPlaceholderText("如：双人烤肉套餐")
        layout.addRow("套餐名", self.package)

        self.amount = QtWidgets.QDoubleSpinBox()
        self.amount.setRange(0, 99999)
        self.amount.setDecimals(2)
        layout.addRow("套餐金额", self.amount)

        self.people = QtWidgets.QSpinBox()
        self.people.setRange(1, 30)
        self.people.setValue(2)
        layout.addRow("就餐人数", self.people)

        info = QtWidgets.QLabel("说明：券码核销自动开台，但不会自动加小料/餐具/生菜，"
                                "可在订单里手动添加。一桌限一张券。")
        info.setWordWrap(True)
        info.setStyleSheet("color:#666;")
        layout.addRow(info)

        btn = QtWidgets.QPushButton("确认核销并开台")
        btn.setStyleSheet(
            "background:#10b981;color:white;padding:10px;font-size:13pt;")
        btn.clicked.connect(self.do_redeem)
        layout.addRow(btn)

        refresh = QtWidgets.QPushButton("刷新桌台列表")
        refresh.clicked.connect(self.reload_tables)
        layout.addRow(refresh)

    def reload_tables(self):
        self.table_combo.clear()
        for t in services.list_tables():
            label = f"{t['table_no']}  {'占用' if t['status']=='open' else '空闲'}"
            self.table_combo.addItem(label, t["id"])

    def do_redeem(self):
        if not self.code.text().strip():
            QtWidgets.QMessageBox.warning(self, "提示", "请扫描或输入券码")
            return
        try:
            order_id = services.redeem_coupon(
                self.table_combo.currentData(),
                self.platform.currentText(),
                self.code.text().strip(),
                self.package.text().strip(),
                float(self.amount.value()),
                self.people.value(),
                self.current_user["username"],
            )
        except Exception as e:
            QtWidgets.QMessageBox.warning(self, "核销失败", str(e))
            return
        # 触发出单（即使本轮无菜品，前台也打个开台券码凭据）
        order = services.get_order(order_id)
        table = services.get_table(order["table_id"])
        items = services.get_order_items(order_id)
        if items:
            printer.print_new_round(order, table["table_no"], items, 1)
        else:
            # 仅打前台凭据
            from datetime import datetime as _dt
            text = (f"*** 券码核销凭据 ***\n"
                    f"桌号:{table['table_no']}  人数:{self.people.value()}\n"
                    f"平台:{self.platform.currentText()}\n"
                    f"券号:{self.code.text().strip()}\n"
                    f"套餐:{self.package.text().strip()}\n"
                    f"金额:¥{self.amount.value():.2f}\n"
                    f"操作:{self.current_user['username']}\n"
                    f"时间:{_dt.now().strftime('%H:%M:%S')}\n\n\n")
            printer._try_print("front", text, order_id=order_id, job_type="coupon")
        QtWidgets.QMessageBox.information(self, "成功",
                                          "核销成功，已自动开台")
        self.code.clear()
        self.package.clear()
        self.amount.setValue(0)
        self.reload_tables()
