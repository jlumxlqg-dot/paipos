"""SQLite 数据访问层。轻量直接，没用 ORM，避免依赖膨胀。"""
import sqlite3
import threading
from contextlib import contextmanager
from datetime import datetime
from typing import Iterable, List, Optional, Tuple

from .config import DB_PATH, config

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT UNIQUE NOT NULL,
    password_hash TEXT NOT NULL,
    role TEXT NOT NULL CHECK(role IN ('admin','cashier')),
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS categories (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT UNIQUE NOT NULL,
    print_target TEXT NOT NULL DEFAULT 'front' CHECK(print_target IN ('front','kitchen')),
    sort_order INTEGER DEFAULT 0
);

CREATE TABLE IF NOT EXISTS dishes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    category_id INTEGER NOT NULL REFERENCES categories(id),
    price REAL NOT NULL,
    unit TEXT DEFAULT '份',
    is_active INTEGER DEFAULT 1,
    sort_order INTEGER DEFAULT 0,
    note TEXT
);

CREATE TABLE IF NOT EXISTS tables (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    table_no TEXT UNIQUE NOT NULL,
    seat_count INTEGER DEFAULT 4,
    status TEXT NOT NULL DEFAULT 'idle' CHECK(status IN ('idle','open')),
    current_order_id INTEGER
);

CREATE TABLE IF NOT EXISTS orders (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    order_no TEXT UNIQUE NOT NULL,
    table_id INTEGER NOT NULL REFERENCES tables(id),
    people INTEGER DEFAULT 1,
    open_time TEXT NOT NULL,
    close_time TEXT,
    status TEXT NOT NULL DEFAULT 'open' CHECK(status IN ('open','paid','refunded','cancelled')),
    total REAL DEFAULT 0,
    paid REAL DEFAULT 0,
    pay_method TEXT,
    coupon_type TEXT,
    coupon_code TEXT,
    coupon_amount REAL DEFAULT 0,
    source TEXT DEFAULT 'pos' CHECK(source IN ('pos','qr','coupon')),
    operator TEXT,
    remark TEXT
);

CREATE TABLE IF NOT EXISTS order_items (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    order_id INTEGER NOT NULL REFERENCES orders(id) ON DELETE CASCADE,
    dish_id INTEGER NOT NULL REFERENCES dishes(id),
    dish_name TEXT NOT NULL,
    category_name TEXT NOT NULL,
    print_target TEXT NOT NULL,
    qty REAL NOT NULL,
    unit TEXT,
    price REAL NOT NULL,
    subtotal REAL NOT NULL,
    is_refunded INTEGER DEFAULT 0,
    round_no INTEGER DEFAULT 1,
    created_at TEXT NOT NULL,
    note TEXT
);

CREATE TABLE IF NOT EXISTS print_jobs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    order_id INTEGER REFERENCES orders(id),
    target TEXT NOT NULL,
    job_type TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending',
    attempts INTEGER DEFAULT 0,
    payload TEXT,
    error TEXT,
    created_at TEXT NOT NULL,
    finished_at TEXT
);

CREATE TABLE IF NOT EXISTS coupons (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    order_id INTEGER REFERENCES orders(id),
    platform TEXT NOT NULL CHECK(platform IN ('meituan','douyin','other')),
    code TEXT NOT NULL,
    package_name TEXT,
    amount REAL DEFAULT 0,
    people INTEGER DEFAULT 0,
    operator TEXT,
    redeemed_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_orders_open_time ON orders(open_time);
CREATE INDEX IF NOT EXISTS idx_orders_status ON orders(status);
CREATE INDEX IF NOT EXISTS idx_items_order ON order_items(order_id);
CREATE INDEX IF NOT EXISTS idx_coupons_redeemed ON coupons(redeemed_at);
"""

_lock = threading.RLock()
_conn: Optional[sqlite3.Connection] = None


def get_conn() -> sqlite3.Connection:
    global _conn
    if _conn is None:
        _conn = sqlite3.connect(str(DB_PATH), check_same_thread=False, timeout=5)
        _conn.row_factory = sqlite3.Row
        _conn.execute("PRAGMA journal_mode=WAL")
        _conn.execute("PRAGMA foreign_keys=ON")
    return _conn


@contextmanager
def cursor():
    with _lock:
        conn = get_conn()
        cur = conn.cursor()
        try:
            yield cur
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            cur.close()


def init_db():
    with cursor() as cur:
        cur.executescript(SCHEMA)
    _seed_if_empty()


def _seed_if_empty():
    import hashlib
    with cursor() as cur:
        cur.execute("SELECT COUNT(*) FROM users")
        if cur.fetchone()[0] == 0:
            now = datetime.now().isoformat(timespec="seconds")
            pwd = hashlib.sha256("1234".encode()).hexdigest()
            cur.execute(
                "INSERT INTO users(username,password_hash,role,created_at) VALUES(?,?,?,?)",
                ("admin", pwd, "admin", now),
            )

        cur.execute("SELECT COUNT(*) FROM tables")
        if cur.fetchone()[0] == 0:
            n = config.get("table_count", 27)
            for i in range(1, n + 1):
                cur.execute(
                    "INSERT INTO tables(table_no, seat_count, status) VALUES(?,?,?)",
                    (f"{i:02d}", 4, "idle"),
                )

        cur.execute("SELECT COUNT(*) FROM categories")
        if cur.fetchone()[0] == 0:
            kitchen_cats = set(config.get("kitchen_categories", []) or [])
            seed_cats = ["招牌", "牛肉类", "羊肉类", "猪肉类", "海鲜", "小龙虾",
                         "凉菜", "主食", "酒水", "饮料", "餐具小料"]
            for i, name in enumerate(seed_cats):
                target = "kitchen" if name in kitchen_cats else "front"
                cur.execute(
                    "INSERT INTO categories(name,print_target,sort_order) VALUES(?,?,?)",
                    (name, target, i),
                )

        cur.execute("SELECT COUNT(*) FROM dishes")
        if cur.fetchone()[0] == 0:
            cur.execute("SELECT id, name FROM categories")
            cat_map = {row["name"]: row["id"] for row in cur.fetchall()}
            seeds = [
                ("牛吊龙", "招牌", 25, "份"),
                ("牛板筋", "牛肉类", 15, "份"),
                ("生菜畅吃", "凉菜", 5, "份"),
                ("羊排肉", "羊肉类", 24, "份"),
                ("椒盐五花", "猪肉类", 10, "份"),
                ("包浆豆腐", "凉菜", 5, "份"),
                ("脆皮年糕", "主食", 5, "份"),
                ("土豆片", "凉菜", 3, "份"),
                ("苕皮", "主食", 5, "份"),
                ("金针菇", "凉菜", 3, "份"),
                ("豆干", "凉菜", 5, "份"),
                ("老雪花", "酒水", 15, "瓶"),
                ("小料", "餐具小料", 3, "份"),
                ("餐具", "餐具小料", 2, "套"),
            ]
            for i, (name, cat, price, unit) in enumerate(seeds):
                cur.execute(
                    "INSERT INTO dishes(name,category_id,price,unit,sort_order) VALUES(?,?,?,?,?)",
                    (name, cat_map[cat], price, unit, i),
                )


# ---------- 查询/操作辅助 ----------

def fetch_all(sql: str, params: Iterable = ()) -> List[sqlite3.Row]:
    with cursor() as cur:
        cur.execute(sql, tuple(params))
        return cur.fetchall()


def fetch_one(sql: str, params: Iterable = ()) -> Optional[sqlite3.Row]:
    with cursor() as cur:
        cur.execute(sql, tuple(params))
        return cur.fetchone()


def execute(sql: str, params: Iterable = ()) -> int:
    with cursor() as cur:
        cur.execute(sql, tuple(params))
        return cur.lastrowid


def gen_order_no(table_no: str) -> str:
    return f"{table_no}{datetime.now().strftime('%y%m%d%H%M%S')}"
