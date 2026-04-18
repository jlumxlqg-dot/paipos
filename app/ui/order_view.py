"""单桌点菜与结账窗口。
左侧：菜品分类 + 列表（点击加入当前轮次）
右侧：当前订单明细 + 操作（保存出单 / 加菜 / 退菜 / 结账 / 重打）
"""
from collections import defaultdict
from datetime import datetime

from PyQt5 import QtCore, QtWidgets

from .. import printer, services


class OrderView(QtWidgets.QDialog):
    closed = QtCore.pyqtSignal()

    def __init__(self, order_id: int, current_user: dict, parent=None):
        super().__init__(parent)
        self.order_id = order_id
        self.current_user = current_user
        self.pending = []  # [(dish_id, name, qty, price)]
        self.setWindowTitle("点菜")
        self.resize(1100, 700)

        layout = QtWidgets.QHBoxLayout(self)

        # ---- 左侧菜品 ----
        left = QtWidgets.QVBoxLayout()
        self.cat_tabs = QtWidgets.QTabWidget()
        left.addWidget(self.cat_tabs, 1)
        layout.addLayout(left, 3)

        # ---- 右侧订单 ----
        right = QtWidgets.QVBoxLayout()
        self.header_label = QtWidgets.QLabel()
        self.header_label.setStyleSheet("font-size:14pt;font-weight:bold;")
        right.addWidget(self.header_label)

        self.tree = QtWidgets.QTreeWidget()
        self.tree.setHeaderLabels(["项目", "数量", "单价", "小计", "状态"])
        self.tree.setColumnWidth(0, 180)
        right.addWidget(self.tree, 1)

        self.pending_list = QtWidgets.QListWidget()
        self.pending_list.setMaximumHeight(140)
        right.addWidget(QtWidgets.QLabel("本轮待出单 (保存出单后推送后厨/前台):"))
        right.addWidget(self.pending_list)

        # 操作按钮
        btn_row1 = QtWidgets.QHBoxLayout()
        self.btn_save_round = QtWidgets.QPushButton("保存并出单（本轮加菜）")
        self.btn_save_round.setStyleSheet("background:#10b981;color:white;padding:8px;")
        self.btn_save_round.clicked.connect(self.save_round)
        self.btn_clear_pending = QtWidgets.QPushButton("清空本轮")
        self.btn_clear_pending.clicked.connect(self.clear_pending)
        btn_row1.addWidget(self.btn_save_round)
        btn_row1.addWidget(self.btn_clear_pending)
        right.addLayout(btn_row1)

        btn_row2 = QtWidgets.QHBoxLayout()
        self.btn_refund = QtWidgets.QPushButton("退选中菜")
        self.btn_refund.clicked.connect(self.refund_selected)
        self.btn_reprint = QtWidgets.QPushButton("重打小票")
        self.btn_reprint.clicked.connect(self.reprint)
        self.btn_cancel = QtWidgets.QPushButton("取消订单")
        self.btn_cancel.clicked.connect(self.cancel_order)
        btn_row2.addWidget(self.btn_refund)
        btn_row2.addWidget(self.btn_reprint)
        btn_row2.addWidget(self.btn_cancel)
        right.addLayout(btn_row2)

        right.addStretch(0)
        self.total_label = QtWidgets.QLabel()
        self.total_label.setStyleSheet("font-size:18pt;color:#dc2626;font-weight:bold;")
        right.addWidget(self.total_label)

        self.btn_settle = QtWidgets.QPushButton("结账")
        self.btn_settle.setStyleSheet(
            "background:#dc2626;color:white;padding:14px;font-size:14pt;")
        self.btn_settle.clicked.connect(self.settle)
        right.addWidget(self.btn_settle)

        right_w = QtWidgets.QWidget()
        right_w.setLayout(right)
        layout.addWidget(right_w, 2)

        self.load_dishes()
        self.refresh()

    def closeEvent(self, e):
        self.closed.emit()
        super().closeEvent(e)

    # ---------- 菜品 ----------

    def load_dishes(self):
        dishes = services.list_dishes(active_only=True)
        by_cat = defaultdict(list)
        for d in dishes:
            by_cat[d["category_name"]].append(d)
        for cat_name, items in by_cat.items():
            page = QtWidgets.QWidget()
            grid = QtWidgets.QGridLayout(page)
            grid.setSpacing(6)
            for idx, d in enumerate(items):
                btn = QtWidgets.QPushButton(f"{d['name']}\n¥{d['price']:.2f}")
                btn.setFixedHeight(70)
                btn.setStyleSheet(
                    "background:#fff;border:1px solid #ddd;border-radius:6px;"
                    "font-size:11pt;")
                btn.clicked.connect(lambda _, dish=d: self.add_pending(dish))
                grid.addWidget(btn, idx // 4, idx % 4)
            grid.setRowStretch(grid.rowCount(), 1)
            scroll = QtWidgets.QScrollArea()
            scroll.setWidgetResizable(True)
            scroll.setWidget(page)
            self.cat_tabs.addTab(scroll, cat_name)

    # ---------- 待出单 ----------

    def add_pending(self, dish: dict):
        for i, (did, _name, qty, _p) in enumerate(self.pending):
            if did == dish["id"]:
                self.pending[i] = (did, dish["name"], qty + 1, dish["price"])
                self.refresh_pending()
                return
        self.pending.append((dish["id"], dish["name"], 1, dish["price"]))
        self.refresh_pending()

    def refresh_pending(self):
        self.pending_list.clear()
        for did, name, qty, price in self.pending:
            self.pending_list.addItem(f"{name}  x{qty:g}  ¥{price*qty:.2f}")

    def clear_pending(self):
        self.pending.clear()
        self.refresh_pending()

    def save_round(self):
        if not self.pending:
            QtWidgets.QMessageBox.information(self, "提示", "本轮没有要加的菜")
            return
        items = [(did, qty) for did, _n, qty, _p in self.pending]
        round_no = services.add_round(self.order_id, items)
        order = services.get_order(self.order_id)
        table = services.get_table(order["table_id"])
        # 仅打本轮新增
        new_items = [it for it in services.get_order_items(self.order_id)
                     if it["round_no"] == round_no]
        printer.print_new_round(order, table["table_no"], new_items, round_no)
        self.pending.clear()
        self.refresh()

    # ---------- 已下单刷新 ----------

    def refresh(self):
        order = services.get_order(self.order_id)
        if not order:
            self.close()
            return
        table = services.get_table(order["table_id"])
        self.header_label.setText(
            f"桌号 {table['table_no']}  人数 {order['people']}  "
            f"单号 {order['order_no'][-8:]}  来源 {order['source']}")
        self.tree.clear()
        items = services.get_order_items(self.order_id)
        rounds = defaultdict(list)
        for it in items:
            rounds[it["round_no"]].append(it)
        for rn in sorted(rounds.keys()):
            top = QtWidgets.QTreeWidgetItem(
                [f"第 {rn} 次", "", "", "", ""])
            top.setExpanded(True)
            for it in rounds[rn]:
                child = QtWidgets.QTreeWidgetItem([
                    it["dish_name"],
                    f"{it['qty']:g}{it['unit'] or ''}",
                    f"{it['price']:.2f}",
                    f"{it['subtotal']:.2f}",
                    "已退" if it["is_refunded"] else "",
                ])
                child.setData(0, QtCore.Qt.UserRole, it["id"])
                top.addChild(child)
            self.tree.addTopLevelItem(top)
            top.setExpanded(True)
        self.total_label.setText(f"应收：¥{order['total']:.2f}")
        self.refresh_pending()

    # ---------- 退菜 / 重打 / 取消 ----------

    def refund_selected(self):
        sel = self.tree.currentItem()
        if not sel or sel.parent() is None:
            QtWidgets.QMessageBox.information(self, "提示", "请选择一道菜")
            return
        item_id = sel.data(0, QtCore.Qt.UserRole)
        if not item_id:
            return
        if QtWidgets.QMessageBox.question(
                self, "确认", f"确认退掉 {sel.text(0)}？") \
                != QtWidgets.QMessageBox.Yes:
            return
        services.refund_item(item_id)
        self.refresh()

    def reprint(self):
        order = services.get_order(self.order_id)
        table = services.get_table(order["table_id"])
        items = services.get_order_items(self.order_id)
        ok = printer.reprint_order(order, table["table_no"], items)
        QtWidgets.QMessageBox.information(
            self, "重打", "已发送重打" if ok else "打印失败，请检查打印机")

    def cancel_order(self):
        if QtWidgets.QMessageBox.question(
                self, "取消订单",
                "整单作废？此操作会释放桌台。") != QtWidgets.QMessageBox.Yes:
            return
        services.cancel_order(self.order_id)
        self.close()

    # ---------- 结账 ----------

    def settle(self):
        order = services.get_order(self.order_id)
        if order["total"] <= 0:
            QtWidgets.QMessageBox.warning(self, "提示", "订单金额为 0，无法结账")
            return
        dlg = SettleDialog(order, self)
        if dlg.exec_() != QtWidgets.QDialog.Accepted:
            return
        method, paid, coupon = dlg.result()
        services.settle_order(self.order_id, method, paid, coupon)
        order = services.get_order(self.order_id)
        table = services.get_table(order["table_id"])
        items = services.get_order_items(self.order_id)
        printer.print_settlement(order, table["table_no"], items)
        QtWidgets.QMessageBox.information(self, "结账成功",
                                          f"实收 ¥{paid:.2f}，已出结算单")
        self.close()


class SettleDialog(QtWidgets.QDialog):
    def __init__(self, order: dict, parent=None):
        super().__init__(parent)
        self.setWindowTitle("结账")
        layout = QtWidgets.QFormLayout(self)
        self.method = QtWidgets.QComboBox()
        self.method.addItems(["微信", "支付宝", "现金", "美团券", "抖音券", "其他"])
        layout.addRow("支付方式", self.method)
        self.coupon_input = QtWidgets.QDoubleSpinBox()
        self.coupon_input.setRange(0, 99999)
        self.coupon_input.setDecimals(2)
        layout.addRow("券抵扣金额", self.coupon_input)
        self.paid_input = QtWidgets.QDoubleSpinBox()
        self.paid_input.setRange(0, 999999)
        self.paid_input.setDecimals(2)
        self.paid_input.setValue(order["total"])
        layout.addRow("实收金额", self.paid_input)

        info = QtWidgets.QLabel(f"应收：¥{order['total']:.2f}")
        info.setStyleSheet("color:#dc2626;font-weight:bold;")
        layout.addRow(info)
        self.coupon_input.valueChanged.connect(self._sync_paid)

        btns = QtWidgets.QDialogButtonBox(
            QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel)
        btns.accepted.connect(self.accept)
        btns.rejected.connect(self.reject)
        layout.addRow(btns)
        self._order = order

    def _sync_paid(self, v):
        rest = max(0.0, self._order["total"] - v)
        self.paid_input.setValue(rest)

    def result(self):
        return (self.method.currentText(),
                float(self.paid_input.value()),
                float(self.coupon_input.value()))
