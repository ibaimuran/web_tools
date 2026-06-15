"""
全局配置 — 环境变量 + API 注册表
"""
import json
import os
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(PROJECT_ROOT))

# 加载 .env 文件（如存在）
try:
    from dotenv import load_dotenv
    load_dotenv(PROJECT_ROOT / ".env")
except ImportError:
    pass

# ===================== 从 JSON 加载 API 配置 =====================
_apis_json_path = PROJECT_ROOT / "apis" / "jsonplaceholder_apis.json"
_loaded_apis: dict[str, dict] = {}

if _apis_json_path.exists():
    with open(_apis_json_path, "r", encoding="utf-8") as _f:
        _data = json.load(_f)
    for _api in _data.get("apis", []):
        _name = _api["name"]
        _loaded_apis[_name] = {
            "name": _api["display_name"],
            "base_url": os.getenv(f"{_name.upper()}_BASE_URL", _api["base_url"]),
            "method": _api.get("method", "GET"),
            "api_key": os.getenv("WEATHER_API_KEY", "") if _api.get("api_key_var") else None,
            "api_key_var": _api.get("api_key_var"),
            "enabled": True,
        }
else:
    _loaded_apis = {}

APIS: dict[str, dict] = _loaded_apis

# ===================== DeepSeek AI 配置 =====================
DEEPSEEK_API_KEY: str = os.getenv("DEEPSEEK_API_KEY", "")
DEEPSEEK_BASE_URL: str = os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com")
DEEPSEEK_MODEL: str = os.getenv("DEEPSEEK_MODEL", "deepseek-chat")
DEEPSEEK_TEMPERATURE: float = float(os.getenv("DEEPSEEK_TEMPERATURE", "0.1"))
DEEPSEEK_MAX_TOKENS: int = int(os.getenv("DEEPSEEK_MAX_TOKENS", "4000"))

# ===================== 基础配置 =====================
TIMEOUT: int = int(os.getenv("HTTP_TIMEOUT", "10"))


def get_api_config(api_name: str) -> dict | None:
    return APIS.get(api_name)


def list_enabled_apis() -> list[str]:
    return [name for name, cfg in APIS.items() if cfg.get("enabled", True)]
