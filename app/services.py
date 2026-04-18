"""业务服务：开台、点菜、加菜、结账、退款、券码核销。"""
import hashlib
from datetime import datetime
from typing import Dict, List, Optional, Tuple

from . import db
from .config import config


# ---------- 用户 ----------

def hash_pwd(p: str) -> str:
    return hashlib.sha256(p.encode()).hexdigest()


def authenticate(username: str, password: str) -> Optional[dict]:
    row = db.fetch_one(
        "SELECT * FROM users WHERE username=? AND password_hash=?",
        (username, hash_pwd(password)),
    )
    return dict(row) if row else None


def change_password(user_id: int, new_password: str):
    db.execute("UPDATE users SET password_hash=? WHERE id=?",
               (hash_pwd(new_password), user_id))


# ---------- 桌台 ----------

def list_tables() -> List[dict]:
    rows = db.fetch_all("SELECT * FROM tables ORDER BY table_no")
    return [dict(r) for r in rows]


def get_table(table_id: int) -> Optional[dict]:
    r = db.fetch_one("SELECT * FROM tables WHERE id=?", (table_id,))
    return dict(r) if r else None


def add_table(table_no: str, seat_count: int = 4) -> int:
    return db.execute(
        "INSERT INTO tables(table_no, seat_count, status) VALUES(?,?,?)",
        (table_no, seat_count, "idle"),
    )


def update_table(table_id: int, table_no: str, seat_count: int):
    db.execute("UPDATE tables SET table_no=?, seat_count=? WHERE id=?",
               (table_no, seat_count, table_id))


def delete_table(table_id: int):
    db.execute("DELETE FROM tables WHERE id=? AND status='idle'", (table_id,))


# ---------- 菜品 / 分类 ----------

def list_categories() -> List[dict]:
    return [dict(r) for r in db.fetch_all(
        "SELECT * FROM categories ORDER BY sort_order, id")]


def add_category(name: str, print_target: str = "front") -> int:
    return db.execute(
        "INSERT INTO categories(name,print_target,sort_order) VALUES(?,?,?)",
        (name, print_target, 99),
    )


def update_category(cat_id: int, name: str, print_target: str):
    db.execute("UPDATE categories SET name=?, print_target=? WHERE id=?",
               (name, print_target, cat_id))


def delete_category(cat_id: int):
    db.execute("DELETE FROM categories WHERE id=?", (cat_id,))


def list_dishes(active_only: bool = True) -> List[dict]:
    sql = ("SELECT d.*, c.name AS category_name, c.print_target "
           "FROM dishes d JOIN categories c ON c.id=d.category_id ")
    if active_only:
        sql += "WHERE d.is_active=1 "
    sql += "ORDER BY c.sort_order, d.sort_order, d.id"
    return [dict(r) for r in db.fetch_all(sql)]


def add_dish(name: str, category_id: int, price: float, unit: str = "份") -> int:
    return db.execute(
        "INSERT INTO dishes(name,category_id,price,unit) VALUES(?,?,?,?)",
        (name, category_id, price, unit),
    )


def update_dish(dish_id: int, name: str, category_id: int, price: float,
                unit: str, is_active: int):
    db.execute(
        "UPDATE dishes SET name=?, category_id=?, price=?, unit=?, is_active=? WHERE id=?",
        (name, category_id, price, unit, is_active, dish_id),
    )


def delete_dish(dish_id: int):
    db.execute("UPDATE dishes SET is_active=0 WHERE id=?", (dish_id,))


# ---------- 订单 ----------

def open_table(table_id: int, people: int, operator: str,
               source: str = "pos") -> int:
    table = get_table(table_id)
    if not table:
        raise ValueError("桌台不存在")
    if table["status"] == "open" and table["current_order_id"]:
        return table["current_order_id"]
    now = datetime.now().isoformat(timespec="seconds")
    order_no = db.gen_order_no(table["table_no"])
    order_id = db.execute(
        "INSERT INTO orders(order_no,table_id,people,open_time,status,source,operator) "
        "VALUES(?,?,?,?,?,?,?)",
        (order_no, table_id, people, now, "open", source, operator),
    )
    db.execute("UPDATE tables SET status='open', current_order_id=? WHERE id=?",
               (order_id, table_id))
    if source == "pos" or source == "qr":
        _auto_add_dishes(order_id, people)
    return order_id


def _auto_add_dishes(order_id: int, people: int):
    """按规则自动加品（小料/餐具按人数；生菜每桌 1 份）。
    券码桌（source='coupon'）调用方不会调本函数。"""
    rules = config.get("auto_add", {}) or {}
    side_dishes: List[str] = rules.get("side_dish_per_person", []) or []
    fixed = rules.get("fixed_per_table", []) or []
    dishes = list_dishes(active_only=True)
    by_name = {d["name"]: d for d in dishes}
    for nm in side_dishes:
        d = by_name.get(nm)
        if d:
            add_item(order_id, d["id"], qty=people)
    for item in fixed:
        d = by_name.get(item.get("name"))
        if d:
            add_item(order_id, d["id"], qty=item.get("qty", 1))


def get_order(order_id: int) -> Optional[dict]:
    r = db.fetch_one("SELECT * FROM orders WHERE id=?", (order_id,))
    return dict(r) if r else None


def get_order_items(order_id: int, only_unrefunded: bool = False) -> List[dict]:
    sql = "SELECT * FROM order_items WHERE order_id=?"
    if only_unrefunded:
        sql += " AND is_refunded=0"
    sql += " ORDER BY round_no, id"
    return [dict(r) for r in db.fetch_all(sql, (order_id,))]


def add_item(order_id: int, dish_id: int, qty: float = 1, note: str = "",
             round_no: Optional[int] = None) -> int:
    d = db.fetch_one(
        "SELECT d.*, c.name AS category_name, c.print_target "
        "FROM dishes d JOIN categories c ON c.id=d.category_id WHERE d.id=?",
        (dish_id,))
    if not d:
        raise ValueError("菜品不存在")
    if round_no is None:
        cur = db.fetch_one(
            "SELECT COALESCE(MAX(round_no),0) AS m FROM order_items WHERE order_id=?",
            (order_id,))
        round_no = (cur["m"] or 0) + (1 if (cur["m"] or 0) == 0 else 0)
        if round_no == 0:
            round_no = 1
    subtotal = round(d["price"] * qty, 2)
    now = datetime.now().isoformat(timespec="seconds")
    item_id = db.execute(
        "INSERT INTO order_items(order_id,dish_id,dish_name,category_name,"
        "print_target,qty,unit,price,subtotal,round_no,created_at,note) "
        "VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
        (order_id, dish_id, d["name"], d["category_name"], d["print_target"],
         qty, d["unit"], d["price"], subtotal, round_no, now, note),
    )
    _recalc_total(order_id)
    return item_id


def add_round(order_id: int, items: List[Tuple[int, float]]) -> int:
    """新一轮加菜，返回 round_no。"""
    cur = db.fetch_one(
        "SELECT COALESCE(MAX(round_no),0) AS m FROM order_items WHERE order_id=?",
        (order_id,))
    new_round = (cur["m"] or 0) + 1
    for dish_id, qty in items:
        add_item(order_id, dish_id, qty=qty, round_no=new_round)
    return new_round


def refund_item(item_id: int):
    db.execute("UPDATE order_items SET is_refunded=1 WHERE id=?", (item_id,))
    row = db.fetch_one("SELECT order_id FROM order_items WHERE id=?", (item_id,))
    if row:
        _recalc_total(row["order_id"])


def _recalc_total(order_id: int):
    r = db.fetch_one(
        "SELECT COALESCE(SUM(subtotal),0) AS t FROM order_items "
        "WHERE order_id=? AND is_refunded=0", (order_id,))
    db.execute("UPDATE orders SET total=? WHERE id=?", (r["t"], order_id))


def cancel_order(order_id: int):
    db.execute("UPDATE orders SET status='cancelled', close_time=? WHERE id=?",
               (datetime.now().isoformat(timespec="seconds"), order_id))
    db.execute("UPDATE tables SET status='idle', current_order_id=NULL "
               "WHERE current_order_id=?", (order_id,))


def settle_order(order_id: int, pay_method: str, paid_amount: float,
                 coupon_amount: float = 0) -> dict:
    o = get_order(order_id)
    if not o:
        raise ValueError("订单不存在")
    db.execute(
        "UPDATE orders SET status='paid', pay_method=?, paid=?, coupon_amount=?, close_time=? "
        "WHERE id=?",
        (pay_method, paid_amount, coupon_amount,
         datetime.now().isoformat(timespec="seconds"), order_id))
    db.execute("UPDATE tables SET status='idle', current_order_id=NULL "
               "WHERE current_order_id=?", (order_id,))
    return get_order(order_id)


# ---------- 券码核销 ----------

def redeem_coupon(table_id: int, platform: str, code: str, package_name: str,
                  amount: float, people: int, operator: str) -> int:
    """券码开台：不自动加品，登记一桌一券。"""
    table = get_table(table_id)
    if not table:
        raise ValueError("桌台不存在")
    if table["status"] == "open":
        # 不允许在已开台桌上再叠加券码
        existing = db.fetch_one(
            "SELECT id FROM coupons WHERE order_id=?", (table["current_order_id"],))
        if existing:
            raise ValueError("该桌已使用过券码，不可叠加")
        order_id = table["current_order_id"]
    else:
        now = datetime.now().isoformat(timespec="seconds")
        order_no = db.gen_order_no(table["table_no"])
        order_id = db.execute(
            "INSERT INTO orders(order_no,table_id,people,open_time,status,"
            "source,operator,coupon_type,coupon_code) "
            "VALUES(?,?,?,?,?,?,?,?,?)",
            (order_no, table_id, people, now, "open", "coupon", operator,
             platform, code))
        db.execute(
            "UPDATE tables SET status='open', current_order_id=? WHERE id=?",
            (order_id, table_id))
    cid = db.execute(
        "INSERT INTO coupons(order_id,platform,code,package_name,amount,people,"
        "operator,redeemed_at) VALUES(?,?,?,?,?,?,?,?)",
        (order_id, platform, code, package_name, amount, people, operator,
         datetime.now().isoformat(timespec="seconds")))
    return order_id


# ---------- 统计 ----------

def daily_summary(date_str: str) -> dict:
    """返回 {total, by_method:{...}, refund, coupon_amount, order_count}。"""
    start = f"{date_str} 00:00:00"
    end = f"{date_str} 23:59:59"
    rows = db.fetch_all(
        "SELECT pay_method, SUM(paid) AS s, COUNT(*) AS c FROM orders "
        "WHERE status='paid' AND close_time BETWEEN ? AND ? GROUP BY pay_method",
        (start, end))
    by_method = {(r["pay_method"] or "未知"): r["s"] for r in rows}
    total = sum(by_method.values())
    order_count = db.fetch_one(
        "SELECT COUNT(*) AS c FROM orders WHERE status='paid' "
        "AND close_time BETWEEN ? AND ?", (start, end))["c"]
    refund_row = db.fetch_one(
        "SELECT COALESCE(SUM(subtotal),0) AS s FROM order_items oi "
        "JOIN orders o ON o.id=oi.order_id "
        "WHERE oi.is_refunded=1 AND o.close_time BETWEEN ? AND ?",
        (start, end))
    coupon_row = db.fetch_one(
        "SELECT COALESCE(SUM(amount),0) AS s, COUNT(*) AS c FROM coupons "
        "WHERE redeemed_at BETWEEN ? AND ?", (start, end))
    return {
        "date": date_str,
        "total": round(total, 2),
        "order_count": order_count,
        "by_method": {k: round(v, 2) for k, v in by_method.items()},
        "refund": round(refund_row["s"], 2),
        "coupon_amount": round(coupon_row["s"], 2),
        "coupon_count": coupon_row["c"],
    }


def daily_dish_sales(date_str: str) -> List[dict]:
    start = f"{date_str} 00:00:00"
    end = f"{date_str} 23:59:59"
    rows = db.fetch_all(
        "SELECT oi.dish_name, oi.category_name, "
        "SUM(oi.qty) AS qty, SUM(oi.subtotal) AS amount "
        "FROM order_items oi JOIN orders o ON o.id=oi.order_id "
        "WHERE oi.is_refunded=0 AND o.status='paid' "
        "AND o.close_time BETWEEN ? AND ? "
        "GROUP BY oi.dish_name, oi.category_name "
        "ORDER BY amount DESC", (start, end))
    return [dict(r) for r in rows]
