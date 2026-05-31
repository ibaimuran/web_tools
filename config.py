"""
全局配置 — 从 apis/jsonplaceholder_apis.json 自动加载所有接口
敏感信息优先从环境变量读取
"""
import json
import os
import sys
from pathlib import Path

# ===================== 项目路径 =====================
PROJECT_ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(PROJECT_ROOT))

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

# ===================== 默认配置 =====================
DEFAULT_API = os.getenv("DEFAULT_API", next(iter(APIS.keys()), "posts"))
BASE_URL: str = APIS.get(DEFAULT_API, {}).get("base_url", "")
TIMEOUT: int = int(os.getenv("HTTP_TIMEOUT", "10"))

# ===================== 路径配置 =====================
LOG_DIR: Path = PROJECT_ROOT / "logs"
RAG_PERSIST_DIR: str = str(PROJECT_ROOT / "rag")
TEST_CASES_DIR: str = str(PROJECT_ROOT / "tests" / "test_cases")
EXCEL_OUTPUT_DIR: str = str(PROJECT_ROOT / "tests" / "exports")

# ===================== DeepSeek AI 配置 =====================
DEEPSEEK_API_KEY: str = os.getenv("DEEPSEEK_API_KEY", "sk-972d889bbd414baca8923ecff4e280ef")
DEEPSEEK_BASE_URL: str = os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com")
DEEPSEEK_MODEL: str = os.getenv("DEEPSEEK_MODEL", "deepseek-chat")
DEEPSEEK_TEMPERATURE: float = float(os.getenv("DEEPSEEK_TEMPERATURE", "0.1"))
DEEPSEEK_MAX_TOKENS: int = int(os.getenv("DEEPSEEK_MAX_TOKENS", "4000"))

# ===================== Allure 配置 =====================
ALLURE_RESULTS_DIR: str = "allure-results"
ALLURE_REPORT_DIR: str = "allure-report"

# ===================== 工具函数 =====================

def get_api_config(api_name: str) -> dict | None:
    return APIS.get(api_name)


def list_enabled_apis() -> list[str]:
    return [name for name, cfg in APIS.items() if cfg.get("enabled", True)]


def _validate_config() -> None:
    warnings = []
    if not DEEPSEEK_API_KEY:
        warnings.append("DEEPSEEK_API_KEY 未配置，AI用例生成将不可用")
    for name, cfg in APIS.items():
        if cfg.get("enabled") and cfg.get("api_key_var") and not cfg.get("api_key"):
            warnings.append(f"[{name}] API密钥未配置，相关测试将失败")
    if warnings:
        print("[config] 警告：", file=sys.stderr)
        for w in warnings:
            print(f"  - {w}", file=sys.stderr)


_validate_config()
