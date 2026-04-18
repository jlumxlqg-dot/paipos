"""开发用：随机生成几单已结账订单，方便看统计页面。"""
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app import db, services


def main():
    db.init_db()
    dishes = services.list_dishes()
    tables = services.list_tables()
    for _ in range(5):
        t = random.choice(tables)
        if t["status"] == "open":
            continue
        oid = services.open_table(t["id"], random.randint(1, 4), "admin")
        picks = random.sample(dishes, k=random.randint(2, 5))
        services.add_round(oid, [(d["id"], random.randint(1, 3)) for d in picks])
        order = services.get_order(oid)
        services.settle_order(oid, random.choice(["微信", "支付宝", "现金"]),
                              order["total"], 0)
    print("done")


if __name__ == "__main__":
    main()
