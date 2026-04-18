"""数据备份与远程提醒。
- 每日凌晨打包 SQLite + 配置 → 邮件发送
- 每日营业结束（默认 23:55）通过 webhook 推送日报到飞书/钉钉
"""
import json
import logging
import shutil
import smtplib
import zipfile
from datetime import datetime, timedelta
from email.mime.application import MIMEApplication
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from pathlib import Path
from typing import Optional

import requests

from .config import BACKUP_DIR, DATA_DIR, DB_PATH, LOCAL_PATH, config
from .services import daily_dish_sales, daily_summary

log = logging.getLogger(__name__)


def make_backup_zip(date_str: Optional[str] = None) -> Path:
    date_str = date_str or datetime.now().strftime("%Y%m%d")
    zip_path = BACKUP_DIR / f"pos_backup_{date_str}.zip"
    snap_db = DATA_DIR / f".snap_{date_str}.db"
    shutil.copy2(DB_PATH, snap_db)
    try:
        with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as z:
            z.write(snap_db, arcname="pos.db")
            if LOCAL_PATH.exists():
                z.write(LOCAL_PATH, arcname="config.local.json")
    finally:
        try:
            snap_db.unlink()
        except OSError:
            pass
    return zip_path


def send_backup_email(zip_path: Path) -> bool:
    bcfg = config.get("backup", {}) or {}
    host = bcfg.get("smtp_host")
    user = bcfg.get("smtp_user")
    pwd = bcfg.get("smtp_password")
    to = bcfg.get("to_email")
    if not (host and user and pwd and to):
        log.info("邮件备份未配置完整，跳过")
        return False
    msg = MIMEMultipart()
    msg["From"] = user
    msg["To"] = to
    msg["Subject"] = f"[{config.get('shop_name','收银')}] 数据备份 {zip_path.name}"
    msg.attach(MIMEText("自动备份附件，请妥善保存。", "plain", "utf-8"))
    with open(zip_path, "rb") as f:
        part = MIMEApplication(f.read(), Name=zip_path.name)
    part["Content-Disposition"] = f'attachment; filename="{zip_path.name}"'
    msg.attach(part)
    try:
        port = int(bcfg.get("smtp_port", 465))
        if port == 465:
            with smtplib.SMTP_SSL(host, port, timeout=20) as s:
                s.login(user, pwd)
                s.send_message(msg)
        else:
            with smtplib.SMTP(host, port, timeout=20) as s:
                s.starttls()
                s.login(user, pwd)
                s.send_message(msg)
        return True
    except Exception:
        log.exception("发送备份邮件失败")
        return False


def push_daily_summary(date_str: Optional[str] = None) -> bool:
    """推送日报到飞书/钉钉群。"""
    wcfg = config.get("webhook", {}) or {}
    url = wcfg.get("url")
    wtype = wcfg.get("type", "feishu")
    if not url:
        return False
    date_str = date_str or datetime.now().strftime("%Y-%m-%d")
    s = daily_summary(date_str)
    top = daily_dish_sales(date_str)[:10]
    by_method = "\n".join(f"  · {k}: ¥{v}" for k, v in s["by_method"].items()) \
        or "  · 无"
    top_lines = "\n".join(f"  {i+1}. {d['dish_name']} x{d['qty']:g} ¥{d['amount']:.2f}"
                          for i, d in enumerate(top)) or "  无"
    text = (f"【{config.get('shop_name','')}】{date_str} 日报\n"
            f"营业额：¥{s['total']}（{s['order_count']}单）\n"
            f"支付方式：\n{by_method}\n"
            f"退款：¥{s['refund']}\n"
            f"券码核销：{s['coupon_count']}张 共抵扣 ¥{s['coupon_amount']}\n"
            f"销量 TOP10：\n{top_lines}")
    try:
        if wtype == "feishu":
            payload = {"msg_type": "text", "content": {"text": text}}
        elif wtype == "dingtalk":
            payload = {"msgtype": "text", "text": {"content": text}}
        else:
            payload = {"text": text}
        r = requests.post(url, json=payload, timeout=10)
        return r.status_code == 200
    except Exception:
        log.exception("推送日报失败")
        return False


# ---------- 调度 ----------

_scheduler = None


def start_scheduler():
    global _scheduler
    if _scheduler is not None:
        return
    from apscheduler.schedulers.background import BackgroundScheduler
    from apscheduler.triggers.cron import CronTrigger

    _scheduler = BackgroundScheduler()
    bk_at = (config.get("backup.auto_daily_at") or "03:30").split(":")
    _scheduler.add_job(
        lambda: send_backup_email(make_backup_zip()),
        CronTrigger(hour=int(bk_at[0]), minute=int(bk_at[1])),
        id="daily_backup", replace_existing=True)
    wh_at = (config.get("webhook.daily_summary_at") or "23:55").split(":")
    _scheduler.add_job(
        lambda: push_daily_summary(),
        CronTrigger(hour=int(wh_at[0]), minute=int(wh_at[1])),
        id="daily_summary", replace_existing=True)
    _scheduler.start()
    log.info("调度器启动: 备份 %s 推送 %s", ":".join(bk_at), ":".join(wh_at))


def stop_scheduler():
    global _scheduler
    if _scheduler is not None:
        _scheduler.shutdown(wait=False)
        _scheduler = None
