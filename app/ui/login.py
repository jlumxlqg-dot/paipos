from PyQt5 import QtCore, QtWidgets

from .. import services


class LoginDialog(QtWidgets.QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("登录 - 烤肉收银")
        self.setMinimumWidth(360)
        self.user = None

        layout = QtWidgets.QFormLayout(self)
        self.username = QtWidgets.QLineEdit("admin")
        self.password = QtWidgets.QLineEdit()
        self.password.setEchoMode(QtWidgets.QLineEdit.Password)
        self.password.setPlaceholderText("默认 1234，首次登录请尽快修改")
        layout.addRow("用户名", self.username)
        layout.addRow("密  码", self.password)

        btns = QtWidgets.QDialogButtonBox(
            QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel)
        btns.accepted.connect(self.try_login)
        btns.rejected.connect(self.reject)
        layout.addRow(btns)
        self.password.returnPressed.connect(self.try_login)

    def try_login(self):
        u = self.username.text().strip()
        p = self.password.text()
        user = services.authenticate(u, p)
        if not user:
            QtWidgets.QMessageBox.warning(self, "登录失败", "用户名或密码错误")
            return
        self.user = user
        self.accept()
