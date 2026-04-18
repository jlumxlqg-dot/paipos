"""设置：打印机 / 邮件 / Webhook / 密码 / 桌台。"""
from PyQt5 import QtCore, QtWidgets

from .. import printer, services
from ..config import config


class SettingsView(QtWidgets.QWidget):
    def __init__(self, current_user: dict, parent=None):
        super().__init__(parent)
        self.current_user = current_user
        tabs = QtWidgets.QTabWidget()
        tabs.addTab(self._build_printer_tab(), "打印机")
        tabs.addTab(self._build_backup_tab(), "邮件备份")
        tabs.addTab(self._build_webhook_tab(), "群推送")
        tabs.addTab(self._build_table_tab(), "桌台管理")
        tabs.addTab(self._build_security_tab(), "账号")
        v = QtWidgets.QVBoxLayout(self)
        v.addWidget(tabs)

    # ---------- 打印机 ----------

    def _build_printer_tab(self):
        w = QtWidgets.QWidget()
        layout = QtWidgets.QVBoxLayout(w)
        self.pr_widgets = {}
        for target in ("front", "kitchen"):
            box = QtWidgets.QGroupBox(f"{'前台' if target=='front' else '后厨'}打印机")
            form = QtWidgets.QFormLayout(box)
            cfg = config.get(f"printers.{target}", {}) or {}
            type_cb = QtWidgets.QComboBox()
            type_cb.addItems(["usb", "network", "serial", "dummy"])
            type_cb.setCurrentText(cfg.get("type", "usb"))
            form.addRow("类型", type_cb)
            vid = QtWidgets.QLineEdit(str(cfg.get("vendor_id", "")))
            pid = QtWidgets.QLineEdit(str(cfg.get("product_id", "")))
            form.addRow("USB VID (如 0x0483)", vid)
            form.addRow("USB PID (如 0x5743)", pid)
            host = QtWidgets.QLineEdit(cfg.get("host", ""))
            port = QtWidgets.QSpinBox()
            port.setRange(1, 65535)
            port.setValue(int(cfg.get("port", 9100)))
            form.addRow("网口 IP", host)
            form.addRow("网口端口", port)
            test = QtWidgets.QPushButton("打印测试")
            test.clicked.connect(lambda _, t=target: self._test_printer(t))
            form.addRow(test)
            layout.addWidget(box)
            self.pr_widgets[target] = (type_cb, vid, pid, host, port)
        save = QtWidgets.QPushButton("保存打印机配置")
        save.clicked.connect(self._save_printers)
        layout.addWidget(save)
        layout.addStretch(1)
        return w

    def _test_printer(self, target):
        self._save_printers(silent=True)
        ok = printer.test_print(target)
        QtWidgets.QMessageBox.information(
            self, "测试", "打印成功" if ok else "打印失败，请检查接线和驱动")

    def _save_printers(self, silent=False):
        for target, (type_cb, vid, pid, host, port) in self.pr_widgets.items():
            config.set(f"printers.{target}.type", type_cb.currentText())
            config.set(f"printers.{target}.vendor_id", vid.text().strip())
            config.set(f"printers.{target}.product_id", pid.text().strip())
            config.set(f"printers.{target}.host", host.text().strip())
            config.set(f"printers.{target}.port", port.value())
        config.save()
        if not silent:
            QtWidgets.QMessageBox.information(self, "保存", "已保存")

    # ---------- 邮件 ----------

    def _build_backup_tab(self):
        w = QtWidgets.QWidget()
        form = QtWidgets.QFormLayout(w)
        bk = config.get("backup", {}) or {}
        self.bk_host = QtWidgets.QLineEdit(bk.get("smtp_host", ""))
        self.bk_port = QtWidgets.QSpinBox()
        self.bk_port.setRange(1, 65535)
        self.bk_port.setValue(int(bk.get("smtp_port", 465)))
        self.bk_user = QtWidgets.QLineEdit(bk.get("smtp_user", ""))
        self.bk_pwd = QtWidgets.QLineEdit(bk.get("smtp_password", ""))
        self.bk_pwd.setEchoMode(QtWidgets.QLineEdit.Password)
        self.bk_to = QtWidgets.QLineEdit(bk.get("to_email", ""))
        self.bk_at = QtWidgets.QLineEdit(bk.get("auto_daily_at", "03:30"))
        form.addRow("SMTP 服务器", self.bk_host)
        form.addRow("端口（465 SSL / 587 TLS）", self.bk_port)
        form.addRow("发件邮箱", self.bk_user)
        form.addRow("授权码/密码", self.bk_pwd)
        form.addRow("收件邮箱", self.bk_to)
        form.addRow("每天备份时间 (HH:MM)", self.bk_at)
        save = QtWidgets.QPushButton("保存")
        save.clicked.connect(self._save_backup)
        form.addRow(save)
        return w

    def _save_backup(self):
        config.set("backup.smtp_host", self.bk_host.text().strip())
        config.set("backup.smtp_port", self.bk_port.value())
        config.set("backup.smtp_user", self.bk_user.text().strip())
        config.set("backup.smtp_password", self.bk_pwd.text())
        config.set("backup.to_email", self.bk_to.text().strip())
        config.set("backup.auto_daily_at", self.bk_at.text().strip())
        config.save()
        QtWidgets.QMessageBox.information(self, "保存", "已保存，重启后生效")

    # ---------- Webhook ----------

    def _build_webhook_tab(self):
        w = QtWidgets.QWidget()
        form = QtWidgets.QFormLayout(w)
        wh = config.get("webhook", {}) or {}
        self.wh_type = QtWidgets.QComboBox()
        self.wh_type.addItems(["feishu", "dingtalk", "custom"])
        self.wh_type.setCurrentText(wh.get("type", "feishu"))
        self.wh_url = QtWidgets.QLineEdit(wh.get("url", ""))
        self.wh_at = QtWidgets.QLineEdit(wh.get("daily_summary_at", "23:55"))
        form.addRow("平台", self.wh_type)
        form.addRow("机器人 Webhook URL", self.wh_url)
        form.addRow("每日推送时间 (HH:MM)", self.wh_at)
        save = QtWidgets.QPushButton("保存")
        save.clicked.connect(self._save_webhook)
        form.addRow(save)
        return w

    def _save_webhook(self):
        config.set("webhook.type", self.wh_type.currentText())
        config.set("webhook.url", self.wh_url.text().strip())
        config.set("webhook.daily_summary_at", self.wh_at.text().strip())
        config.save()
        QtWidgets.QMessageBox.information(self, "保存", "已保存，重启后生效")

    # ---------- 桌台 ----------

    def _build_table_tab(self):
        w = QtWidgets.QWidget()
        v = QtWidgets.QVBoxLayout(w)
        self.tbl = QtWidgets.QTableWidget(0, 4)
        self.tbl.setHorizontalHeaderLabels(["桌号", "座位数", "状态", "操作"])
        self.tbl.horizontalHeader().setSectionResizeMode(
            QtWidgets.QHeaderView.Stretch)
        v.addWidget(self.tbl)
        bar = QtWidgets.QHBoxLayout()
        a = QtWidgets.QPushButton("新增桌号")
        a.clicked.connect(self._add_table)
        s = QtWidgets.QPushButton("保存修改")
        s.clicked.connect(self._save_tables)
        bar.addWidget(a)
        bar.addWidget(s)
        v.addLayout(bar)
        self._reload_tables()
        return w

    def _reload_tables(self):
        rows = services.list_tables()
        self.tbl.setRowCount(len(rows))
        for r, t in enumerate(rows):
            self.tbl.setItem(r, 0, QtWidgets.QTableWidgetItem(t["table_no"]))
            self.tbl.setItem(r, 1, QtWidgets.QTableWidgetItem(str(t["seat_count"])))
            self.tbl.setItem(r, 2, QtWidgets.QTableWidgetItem(t["status"]))
            db = QtWidgets.QPushButton("删除")
            db.clicked.connect(lambda _, tid=t["id"]: self._del_table(tid))
            self.tbl.setCellWidget(r, 3, db)
            self.tbl.item(r, 0).setData(QtCore.Qt.UserRole, t["id"])

    def _add_table(self):
        no, ok = QtWidgets.QInputDialog.getText(self, "新增桌号", "桌号:")
        if ok and no.strip():
            services.add_table(no.strip(), 4)
            self._reload_tables()

    def _del_table(self, tid):
        try:
            services.delete_table(tid)
        except Exception as e:
            QtWidgets.QMessageBox.warning(self, "失败", str(e))
        self._reload_tables()

    def _save_tables(self):
        for r in range(self.tbl.rowCount()):
            tid = self.tbl.item(r, 0).data(QtCore.Qt.UserRole)
            no = self.tbl.item(r, 0).text().strip()
            try:
                seats = int(self.tbl.item(r, 1).text())
            except ValueError:
                seats = 4
            services.update_table(tid, no, seats)
        QtWidgets.QMessageBox.information(self, "保存", "桌台已保存")
        self._reload_tables()

    # ---------- 账号 ----------

    def _build_security_tab(self):
        w = QtWidgets.QWidget()
        form = QtWidgets.QFormLayout(w)
        self.new_pwd = QtWidgets.QLineEdit()
        self.new_pwd.setEchoMode(QtWidgets.QLineEdit.Password)
        self.new_pwd2 = QtWidgets.QLineEdit()
        self.new_pwd2.setEchoMode(QtWidgets.QLineEdit.Password)
        form.addRow("新密码", self.new_pwd)
        form.addRow("再次输入", self.new_pwd2)
        save = QtWidgets.QPushButton(f"修改 {self.current_user['username']} 的密码")
        save.clicked.connect(self._change_pwd)
        form.addRow(save)
        return w

    def _change_pwd(self):
        if self.new_pwd.text() != self.new_pwd2.text():
            QtWidgets.QMessageBox.warning(self, "提示", "两次输入不一致")
            return
        if len(self.new_pwd.text()) < 4:
            QtWidgets.QMessageBox.warning(self, "提示", "密码至少 4 位")
            return
        services.change_password(self.current_user["id"], self.new_pwd.text())
        QtWidgets.QMessageBox.information(self, "成功", "密码已修改，下次登录生效")
        self.new_pwd.clear()
        self.new_pwd2.clear()
