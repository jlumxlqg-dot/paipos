"""菜品与分类管理（仅 admin）。"""
from PyQt5 import QtCore, QtWidgets

from .. import services


class MenuAdmin(QtWidgets.QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        layout = QtWidgets.QHBoxLayout(self)

        # 左：分类
        cat_box = QtWidgets.QVBoxLayout()
        cat_box.addWidget(QtWidgets.QLabel("分类"))
        self.cat_table = QtWidgets.QTableWidget(0, 3)
        self.cat_table.setHorizontalHeaderLabels(["名称", "出单目标", "操作"])
        self.cat_table.horizontalHeader().setSectionResizeMode(
            QtWidgets.QHeaderView.Stretch)
        cat_box.addWidget(self.cat_table)
        cat_btns = QtWidgets.QHBoxLayout()
        bn = QtWidgets.QPushButton("新增分类")
        bn.clicked.connect(self.add_category)
        cat_btns.addWidget(bn)
        bs = QtWidgets.QPushButton("保存修改")
        bs.clicked.connect(self.save_categories)
        cat_btns.addWidget(bs)
        cat_box.addLayout(cat_btns)
        cat_w = QtWidgets.QWidget()
        cat_w.setLayout(cat_box)
        layout.addWidget(cat_w, 2)

        # 右：菜品
        dish_box = QtWidgets.QVBoxLayout()
        dish_box.addWidget(QtWidgets.QLabel("菜品"))
        self.dish_table = QtWidgets.QTableWidget(0, 6)
        self.dish_table.setHorizontalHeaderLabels(
            ["名称", "分类", "价格", "单位", "上架", "操作"])
        self.dish_table.horizontalHeader().setSectionResizeMode(
            QtWidgets.QHeaderView.Stretch)
        dish_box.addWidget(self.dish_table)
        dish_btns = QtWidgets.QHBoxLayout()
        bnd = QtWidgets.QPushButton("新增菜品")
        bnd.clicked.connect(self.add_dish)
        dish_btns.addWidget(bnd)
        bsd = QtWidgets.QPushButton("保存修改")
        bsd.clicked.connect(self.save_dishes)
        dish_btns.addWidget(bsd)
        br = QtWidgets.QPushButton("刷新")
        br.clicked.connect(self.reload)
        dish_btns.addWidget(br)
        dish_box.addLayout(dish_btns)
        dw = QtWidgets.QWidget()
        dw.setLayout(dish_box)
        layout.addWidget(dw, 3)

        self.reload()

    def reload(self):
        self._load_categories()
        self._load_dishes()

    def _load_categories(self):
        cats = services.list_categories()
        self.cat_table.setRowCount(len(cats))
        for r, c in enumerate(cats):
            self.cat_table.setItem(r, 0, QtWidgets.QTableWidgetItem(c["name"]))
            cb = QtWidgets.QComboBox()
            cb.addItems(["front", "kitchen"])
            cb.setCurrentText(c["print_target"])
            self.cat_table.setCellWidget(r, 1, cb)
            del_btn = QtWidgets.QPushButton("删除")
            del_btn.clicked.connect(lambda _, cid=c["id"]: self._del_cat(cid))
            self.cat_table.setCellWidget(r, 2, del_btn)
            self.cat_table.item(r, 0).setData(QtCore.Qt.UserRole, c["id"])

    def _del_cat(self, cid):
        if QtWidgets.QMessageBox.question(self, "删除", "确认删除该分类？") \
                == QtWidgets.QMessageBox.Yes:
            try:
                services.delete_category(cid)
                self.reload()
            except Exception as e:
                QtWidgets.QMessageBox.warning(self, "失败", str(e))

    def add_category(self):
        name, ok = QtWidgets.QInputDialog.getText(self, "新增分类", "分类名:")
        if ok and name.strip():
            services.add_category(name.strip(), "front")
            self.reload()

    def save_categories(self):
        for r in range(self.cat_table.rowCount()):
            cid = self.cat_table.item(r, 0).data(QtCore.Qt.UserRole)
            name = self.cat_table.item(r, 0).text().strip()
            target = self.cat_table.cellWidget(r, 1).currentText()
            services.update_category(cid, name, target)
        QtWidgets.QMessageBox.information(self, "保存", "分类已保存")
        self.reload()

    def _load_dishes(self):
        cats = services.list_categories()
        self._cat_options = [(c["id"], c["name"]) for c in cats]
        dishes = services.list_dishes(active_only=False)
        self.dish_table.setRowCount(len(dishes))
        for r, d in enumerate(dishes):
            self.dish_table.setItem(r, 0, QtWidgets.QTableWidgetItem(d["name"]))
            cb = QtWidgets.QComboBox()
            for cid, cname in self._cat_options:
                cb.addItem(cname, cid)
            cb.setCurrentText(d["category_name"])
            self.dish_table.setCellWidget(r, 1, cb)
            self.dish_table.setItem(r, 2,
                                    QtWidgets.QTableWidgetItem(f"{d['price']}"))
            self.dish_table.setItem(r, 3,
                                    QtWidgets.QTableWidgetItem(d["unit"] or "份"))
            ck = QtWidgets.QCheckBox()
            ck.setChecked(bool(d["is_active"]))
            self.dish_table.setCellWidget(r, 4, ck)
            del_btn = QtWidgets.QPushButton("下架")
            del_btn.clicked.connect(lambda _, did=d["id"]: self._del_dish(did))
            self.dish_table.setCellWidget(r, 5, del_btn)
            self.dish_table.item(r, 0).setData(QtCore.Qt.UserRole, d["id"])

    def _del_dish(self, did):
        services.delete_dish(did)
        self.reload()

    def add_dish(self):
        name, ok = QtWidgets.QInputDialog.getText(self, "新增菜品", "菜品名:")
        if not (ok and name.strip()):
            return
        if not self._cat_options:
            QtWidgets.QMessageBox.warning(self, "失败", "请先创建分类")
            return
        services.add_dish(name.strip(), self._cat_options[0][0], 0.0, "份")
        self.reload()

    def save_dishes(self):
        for r in range(self.dish_table.rowCount()):
            did = self.dish_table.item(r, 0).data(QtCore.Qt.UserRole)
            name = self.dish_table.item(r, 0).text().strip()
            cat_id = self.dish_table.cellWidget(r, 1).currentData()
            try:
                price = float(self.dish_table.item(r, 2).text() or 0)
            except ValueError:
                price = 0
            unit = (self.dish_table.item(r, 3).text() or "份").strip()
            active = 1 if self.dish_table.cellWidget(r, 4).isChecked() else 0
            services.update_dish(did, name, cat_id, price, unit, active)
        QtWidgets.QMessageBox.information(self, "保存", "菜品已保存")
        self.reload()
