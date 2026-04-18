"""日报视图：选日期 → 显示营业额 + 支付分布 + 菜品销量。"""
from datetime import date

from PyQt5 import QtCore, QtWidgets

from .. import backup, services


class StatsView(QtWidgets.QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        layout = QtWidgets.QVBoxLayout(self)

        bar = QtWidgets.QHBoxLayout()
        bar.addWidget(QtWidgets.QLabel("选择日期:"))
        self.date_picker = QtWidgets.QDateEdit(QtCore.QDate.currentDate())
        self.date_picker.setCalendarPopup(True)
        self.date_picker.dateChanged.connect(self.reload)
        bar.addWidget(self.date_picker)
        bar.addStretch(1)
        btn_push = QtWidgets.QPushButton("推送日报到群")
        btn_push.clicked.connect(self.push)
        bar.addWidget(btn_push)
        btn_backup = QtWidgets.QPushButton("立即备份并发邮件")
        btn_backup.clicked.connect(self.do_backup)
        bar.addWidget(btn_backup)
        layout.addLayout(bar)

        self.summary_label = QtWidgets.QLabel()
        self.summary_label.setStyleSheet("font-size:14pt;")
        layout.addWidget(self.summary_label)

        self.dish_table = QtWidgets.QTableWidget(0, 4)
        self.dish_table.setHorizontalHeaderLabels(["菜品", "分类", "销量", "金额"])
        self.dish_table.horizontalHeader().setSectionResizeMode(
            QtWidgets.QHeaderView.Stretch)
        layout.addWidget(self.dish_table, 1)

        self.reload()

    def _date_str(self) -> str:
        return self.date_picker.date().toString("yyyy-MM-dd")

    def reload(self):
        d = self._date_str()
        s = services.daily_summary(d)
        method_str = "  ".join(f"{k}: ¥{v}" for k, v in s["by_method"].items()) \
            or "暂无"
        self.summary_label.setText(
            f"{d}  营业额 ¥{s['total']}  共 {s['order_count']} 单\n"
            f"支付方式：{method_str}\n"
            f"退款 ¥{s['refund']}    "
            f"券码核销 {s['coupon_count']} 张 / 抵扣 ¥{s['coupon_amount']}"
        )
        rows = services.daily_dish_sales(d)
        self.dish_table.setRowCount(len(rows))
        for r, row in enumerate(rows):
            self.dish_table.setItem(r, 0, QtWidgets.QTableWidgetItem(row["dish_name"]))
            self.dish_table.setItem(r, 1, QtWidgets.QTableWidgetItem(row["category_name"]))
            self.dish_table.setItem(r, 2, QtWidgets.QTableWidgetItem(f"{row['qty']:g}"))
            self.dish_table.setItem(r, 3, QtWidgets.QTableWidgetItem(f"{row['amount']:.2f}"))

    def push(self):
        ok = backup.push_daily_summary(self._date_str())
        QtWidgets.QMessageBox.information(
            self, "推送", "已推送" if ok else "推送失败，请检查 Webhook 配置")

    def do_backup(self):
        try:
            zip_path = backup.make_backup_zip()
            ok = backup.send_backup_email(zip_path)
            QtWidgets.QMessageBox.information(
                self, "备份",
                f"已生成备份：{zip_path.name}\n邮件发送：{'成功' if ok else '失败/未配置'}")
        except Exception as e:
            QtWidgets.QMessageBox.warning(self, "备份失败", str(e))
