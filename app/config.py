"""配置加载与保存。
默认从 config.default.json 读取，用户可在 config.local.json 中覆写，
所有运行时修改写到 config.local.json，不动默认。
"""
import json
import os
from pathlib import Path
from typing import Any, Dict

BASE_DIR = Path(__file__).resolve().parent.parent
DEFAULT_PATH = BASE_DIR / "config.default.json"
LOCAL_PATH = BASE_DIR / "config.local.json"
DATA_DIR = BASE_DIR / "data"
DATA_DIR.mkdir(exist_ok=True)
BACKUP_DIR = DATA_DIR / "backups"
BACKUP_DIR.mkdir(exist_ok=True)
DB_PATH = DATA_DIR / "pos.db"


def _deep_merge(base: Dict[str, Any], override: Dict[str, Any]) -> Dict[str, Any]:
    out = dict(base)
    for k, v in override.items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _deep_merge(out[k], v)
        else:
            out[k] = v
    return out


class Config:
    def __init__(self):
        with open(DEFAULT_PATH, "r", encoding="utf-8") as f:
            self._data = json.load(f)
        if LOCAL_PATH.exists():
            with open(LOCAL_PATH, "r", encoding="utf-8") as f:
                self._data = _deep_merge(self._data, json.load(f))

    def get(self, path: str, default=None):
        cur = self._data
        for part in path.split("."):
            if not isinstance(cur, dict) or part not in cur:
                return default
            cur = cur[part]
        return cur

    def set(self, path: str, value):
        parts = path.split(".")
        cur = self._data
        for p in parts[:-1]:
            cur = cur.setdefault(p, {})
        cur[parts[-1]] = value

    def save(self):
        with open(LOCAL_PATH, "w", encoding="utf-8") as f:
            json.dump(self._data, f, ensure_ascii=False, indent=2)

    def all(self) -> Dict[str, Any]:
        return self._data


config = Config()
