"""ESC/POS 打印模块。
支持 USB 与网口两种连接方式，自动按品类分单到前台/后厨。
打印失败会写入 print_jobs 表，外层可重试。
"""
import logging
import threading
from datetime import datetime
from typing import List, Optional

from . import db
from .config import config

log = logging.getLogger(__name__)


def _make_printer(target: str):
    """根据配置构造 escpos 打印机对象。
    懒加载 escpos，避免开发机没有 USB 库时整个程序起不来。"""
    cfg = config.get(f"printers.{target}", {}) or {}
    ptype = cfg.get("type", "usb")
    if ptype == "usb":
        from escpos.printer import Usb
        vid = int(cfg["vendor_id"], 16) if isinstance(cfg.get("vendor_id"), str) \
            else cfg.get("vendor_id")
        pid = int(cfg["product_id"], 16) if isinstance(cfg.get("product_id"), str) \
            else cfg.get("product_id")
        return Usb(vid, pid, timeout=0, in_ep=cfg.get("in_ep", 0x82),
                   out_ep=cfg.get("out_ep", 0x01))
    if ptype == "network":
        from escpos.printer import Network
        return Network(cfg["host"], port=cfg.get("port", 9100), timeout=5)
    if ptype == "serial":
        from escpos.printer import Serial
        return Serial(devfile=cfg["device"], baudrate=cfg.get("baudrate", 9600))
    if ptype == "dummy":
        from escpos.printer import Dummy
        return Dummy()
    raise ValueError(f"未知打印机类型: {ptype}")


# ---------- 小票渲染 ----------

LINE_WIDTH = 32  # 80mm 打印机字符宽（中英混排，按 ESC/POS 默认字体粗算）


def _pad_line(left: str, right: str, width: int = LINE_WIDTH) -> str:
    """中英混排左右对齐：中文按 2 列计算。"""
    def w(s: str) -> int:
        return sum(2 if ord(ch) > 127 else 1 for ch in s)
    space = max(1, width - w(left) - w(right))
    return left + " " * space + right + "\n"


def _hr() -> str:
    return "-" * LINE_WIDTH + "\n"


def render_kitchen_ticket(order: dict, table_no: str, items: List[dict],
                          round_no: int) -> str:
    lines = []
    lines.append("***  后厨出单  ***\n")
    lines.append(_hr())
    lines.append(_pad_line(f"桌号:{table_no}", f"第{round_no}次"))
    lines.append(_pad_line(f"单号:{order['order_no'][-8:]}",
                           datetime.now().strftime("%H:%M:%S")))
    lines.append(_pad_line(f"人数:{order.get('people', 0)}",
                           f"操作:{order.get('operator', '') or ''}"))
    lines.append(_hr())
    for it in items:
        lines.append(_pad_line(it["dish_name"], f"x{it['qty']:g}{it['unit'] or ''}"))
        if it.get("note"):
            lines.append(f"  备注: {it['note']}\n")
    lines.append(_hr())
    return "".join(lines)


def render_front_order_ticket(order: dict, table_no: str, items: List[dict],
                              round_no: int) -> str:
    lines = []
    lines.append(f"{config.get('shop_name', '')}\n")
    lines.append("***  点菜单  ***\n")
    lines.append(_hr())
    lines.append(_pad_line(f"桌号:{table_no}", f"第{round_no}次"))
    lines.append(_pad_line(f"单号:{order['order_no'][-8:]}",
                           datetime.now().strftime("%m-%d %H:%M")))
    lines.append(_pad_line(f"人数:{order.get('people', 0)}",
                           f"操作:{order.get('operator', '') or ''}"))
    if order.get("source") == "coupon":
        lines.append(f"券码:{order.get('coupon_type','')} {order.get('coupon_code','')}\n")
    lines.append(_hr())
    lines.append(_pad_line("项目", "数量  小计"))
    total = 0.0
    for it in items:
        lines.append(_pad_line(it["dish_name"],
                               f"{it['qty']:g}{(it['unit'] or '')}  {it['subtotal']:.2f}"))
        total += it["subtotal"]
    lines.append(_hr())
    lines.append(_pad_line("合计", f"{total:.2f}"))
    lines.append("\n")
    return "".join(lines)


def render_settlement_ticket(order: dict, table_no: str, items: List[dict]) -> str:
    lines = []
    lines.append(f"{config.get('shop_name', '')}\n")
    lines.append("***  结算单  ***\n")
    lines.append(_hr())
    lines.append(_pad_line(f"桌号:{table_no}", f"单号:{order['order_no'][-10:]}"))
    def _fmt(s: str) -> str:
        return (s or "").replace("T", " ")[5:16]
    lines.append(_pad_line(f"开台:{_fmt(order.get('open_time'))}",
                           f"结账:{_fmt(order.get('close_time'))}"))
    lines.append(_pad_line(f"人数:{order.get('people', 0)}",
                           f"操作:{order.get('operator', '') or ''}"))
    lines.append(_hr())
    lines.append(_pad_line("项目", "数量 单价  小计"))
    for it in items:
        flag = "[退]" if it.get("is_refunded") else ""
        lines.append(_pad_line(
            f"{flag}{it['dish_name']}",
            f"{it['qty']:g} {it['price']:.2f} {it['subtotal']:.2f}"))
    lines.append(_hr())
    lines.append(_pad_line("合计", f"{order.get('total', 0):.2f}"))
    if order.get("coupon_amount"):
        lines.append(_pad_line("券抵扣", f"-{order['coupon_amount']:.2f}"))
    pay_amt = order.get("paid", 0) or 0
    lines.append(_pad_line(f"已付({order.get('pay_method','')})", f"{pay_amt:.2f}"))
    lines.append("\n谢谢光临，欢迎再次惠顾！\n\n\n")
    return "".join(lines)


# ---------- 打印分发 ----------

_print_lock = threading.Lock()


def _send_to_printer(target: str, text: str, kick_drawer: bool = False) -> None:
    p = _make_printer(target)
    try:
        p.set(align="left", width=1, height=1)
        p.text(text)
        p.cut()
        if kick_drawer:
            try:
                p.cashdraw(2)
            except Exception:
                log.warning("钱箱开启失败", exc_info=True)
    finally:
        try:
            p.close()
        except Exception:
            pass


def _enqueue_job(order_id: Optional[int], target: str, job_type: str,
                 payload: str, status: str = "pending", error: str = "") -> int:
    return db.execute(
        "INSERT INTO print_jobs(order_id,target,job_type,status,payload,"
        "error,created_at) VALUES(?,?,?,?,?,?,?)",
        (order_id, target, job_type, status, payload, error,
         datetime.now().isoformat(timespec="seconds")))


def _mark_job(job_id: int, status: str, error: str = ""):
    db.execute(
        "UPDATE print_jobs SET status=?, error=?, attempts=attempts+1, finished_at=? WHERE id=?",
        (status, error, datetime.now().isoformat(timespec="seconds"), job_id))


def _try_print(target: str, text: str, kick_drawer: bool = False,
               order_id: Optional[int] = None, job_type: str = "ticket") -> bool:
    with _print_lock:
        job_id = _enqueue_job(order_id, target, job_type, text)
        try:
            _send_to_printer(target, text, kick_drawer=kick_drawer)
            _mark_job(job_id, "ok")
            return True
        except Exception as e:
            log.exception("打印失败 target=%s", target)
            _mark_job(job_id, "failed", str(e))
            return False


def print_new_round(order: dict, table_no: str, items: List[dict],
                    round_no: int) -> dict:
    """按品类分单：后厨品类 → kitchen，其余 → front。"""
    kitchen_cats = set(config.get("kitchen_categories", []) or [])
    kitchen_items = [i for i in items if (i["print_target"] == "kitchen"
                                          or i["category_name"] in kitchen_cats)]
    front_items = [i for i in items if i not in kitchen_items]
    result = {"front": False, "kitchen": False}
    if front_items:
        text = render_front_order_ticket(order, table_no, front_items, round_no)
        result["front"] = _try_print("front", text, order_id=order["id"],
                                     job_type="round_front")
    if kitchen_items:
        text = render_kitchen_ticket(order, table_no, kitchen_items, round_no)
        result["kitchen"] = _try_print("kitchen", text, order_id=order["id"],
                                       job_type="round_kitchen")
    return result


def print_settlement(order: dict, table_no: str, items: List[dict],
                     kick_drawer_for_cash: bool = True) -> bool:
    text = render_settlement_ticket(order, table_no, items)
    kick = kick_drawer_for_cash and (order.get("pay_method") == "现金")
    return _try_print("front", text, kick_drawer=kick,
                      order_id=order["id"], job_type="settlement")


def reprint_order(order: dict, table_no: str, items: List[dict]) -> bool:
    text = render_settlement_ticket(order, table_no, items)
    return _try_print("front", text, order_id=order["id"], job_type="reprint")


def open_cash_drawer() -> bool:
    """空打开钱箱，不出小票。"""
    try:
        p = _make_printer("front")
        try:
            p.cashdraw(2)
        finally:
            try:
                p.close()
            except Exception:
                pass
        return True
    except Exception:
        log.exception("打开钱箱失败")
        return False


def test_print(target: str) -> bool:
    text = (f"*** 打印测试 ***\n"
            f"目标: {target}\n"
            f"时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n"
            f"如果你看到这张纸,打印机配置成功!\n\n\n")
    return _try_print(target, text, job_type="test")
