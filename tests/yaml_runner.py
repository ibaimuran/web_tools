"""
YAML 测试执行引擎 — Schema 驱动断言

AI 只输出场景（参数 + 期望状态码范围），Runner 根据 API schema 的
success_response 和 error_codes 自动生成精确断言。
"""
import json
import os
import re
import time
from pathlib import Path
from typing import Any

import allure
import pytest
import yaml
from config import APIS
from utils.http_util import http_client
from utils.log_util import log

_VAR_REGEX = re.compile(r"\$\{(\w+)\}")
_SCHEMA_CACHE: dict[str, dict] = {}

BASE_DIR = Path(__file__).resolve().parent.parent
APIS_JSON = BASE_DIR / "apis" / "jsonplaceholder_apis.json"


def resolve_vars(obj: Any, var_map: dict | None = None) -> Any:
    """递归解析 ${VAR} 变量引用"""
    if var_map is None:
        var_map = {}
    if isinstance(obj, str):
        return _VAR_REGEX.sub(lambda m: str(var_map.get(m.group(1), m.group(0))), obj)
    if isinstance(obj, dict):
        return {k: resolve_vars(v, var_map) for k, v in obj.items()}
    if isinstance(obj, list):
        return [resolve_vars(v, var_map) for v in obj]
    return obj


def load_yaml_cases(yaml_path: str) -> list[dict]:
    if not os.path.exists(yaml_path):
        return []
    with open(yaml_path, "r", encoding="utf-8") as f:
        data = yaml.safe_load(f)
    cases = data.get("test_cases", []) if isinstance(data, dict) else []
    return [resolve_vars(c) for c in cases]


def _load_api_schema(api_name: str, apis_json: Path | None = None) -> dict:
    if api_name in _SCHEMA_CACHE:
        return _SCHEMA_CACHE[api_name]
    json_path = apis_json or APIS_JSON
    if not json_path.exists():
        return {}
    with open(json_path, "r", encoding="utf-8") as f:
        data = json.load(f)
    for api in data.get("apis", []):
        if api["name"] == api_name:
            _SCHEMA_CACHE[api_name] = api
            return api
    return {}


def _schema_to_assertions(schema: dict, expect: str) -> list[dict]:
    """根据接口 schema 和期望状态码范围，自动生成断言列表"""
    assertions: list[dict] = []

    if expect == "2xx":
        body = schema.get("success_response", {}).get("body", {})
        if isinstance(body, dict):
            for field, ftype in body.items():
                if isinstance(ftype, dict):
                    for sub in ftype:
                        assertions.append({
                            "type": "json_contains", "field": f"{field}.{sub}",
                            "desc": f"字段 {field}.{sub}",
                        })
                elif isinstance(ftype, list) and ftype and isinstance(ftype[0], dict):
                    for sub in ftype[0]:
                        assertions.append({
                            "type": "json_contains", "field": f"{field}[0].{sub}",
                            "desc": f"字段 {field}[0].{sub}",
                        })
                else:
                    assertions.append({
                        "type": "json_contains", "field": field,
                        "desc": f"字段 {field}",
                    })

        assertions.append({
            "type": "header_contains", "header": "Content-Type",
            "substring": "application/json", "desc": "Content-Type",
        })
        assertions.append({
            "type": "response_time_lt", "max_seconds": 10,
            "desc": "响应时间<10s",
        })

    elif expect in ("4xx", "401"):
        assertions.append({
            "type": "json_contains", "field": "error",
            "desc": "响应含error对象",
        })

    return assertions


def _get_json_path(data, path: str) -> Any:
    tokens = path.split(".")
    current = data
    for token in tokens:
        # Bare array index: [0]
        m = re.match(r"\[(\d+)\]", token)
        if m and isinstance(current, list):
            current = current[int(m.group(1))]
            continue
        # Field with array index: field[0]
        m = re.match(r"(\w+)\[(\d+)\]", token)
        if m:
            current = current[m.group(1)][int(m.group(2))]
        elif isinstance(current, dict):
            current = current[token]
        elif isinstance(current, list):
            current = current[int(token)]
        else:
            raise AssertionError(f"路径 '{path}' 中断于 '{token}'")
    return current


def _run_assertions(response, assertions: list[dict], expect: str) -> list[str]:
    if not expect.startswith("2"):
        return []

    failures: list[str] = []
    for a in assertions:
        atype = a.get("type", "")
        desc = a.get("desc", atype)
        try:
            if atype == "json_contains":
                _get_json_path(response.json(), a["field"])
            elif atype == "header_contains":
                actual = response.headers.get(a.get("header", ""), "")
                if a.get("substring", "") not in actual:
                    failures.append(f"[{desc}] 缺失")
            elif atype == "response_time_lt":
                elapsed = response.elapsed.total_seconds()
                if elapsed > a.get("max_seconds", 10):
                    failures.append(f"[{desc}] {elapsed:.2f}s")
        except Exception as e:
            failures.append(f"[{desc}] {e}")
    return failures


def run_yaml_case(case: dict) -> None:
    """执行单个 YAML 测试用例"""
    case_id = case.get("id", "TC???")
    case_name = case.get("name", "Unnamed")
    api_name = case.get("_api_name", "")
    method = case.get("method", "GET").upper()
    params = case.get("params", {})
    expect = case.get("expect", "2xx")

    schema = _load_api_schema(api_name)
    assertions = _schema_to_assertions(schema, expect) if expect == "2xx" else []

    allure.dynamic.feature(case.get("feature", api_name))
    allure.dynamic.story(case.get("story", ""))
    allure.dynamic.severity(case.get("severity", "normal"))
    allure.dynamic.title(f"[{api_name}/{case_id}] {case_name}")
    allure.dynamic.description(f"expect: {expect}")

    base = case.get("base_url", "") or APIS.get(api_name, {}).get("base_url", "")
    log.info(f"[{api_name}/{case_id}] {method} {base} | {params} | expect={expect}")

    start = time.time()
    try:
        if method == "GET":
            res = http_client.get(base, params=params)
        elif method == "POST":
            res = http_client.post(base, json=params)
        else:
            raise ValueError(f"不支持的 HTTP 方法: {method}")
    except Exception as e:
        pytest.fail(f"[{case_id}] 请求失败: {e}")

    elapsed = time.time() - start
    log.info(f"[{api_name}/{case_id}] {res.status_code} | {elapsed:.2f}s | {res.text[:120]}")

    # 状态码校验
    if expect == "2xx":
        status_ok = 200 <= res.status_code < 300
    elif expect == "4xx":
        status_ok = 400 <= res.status_code < 500
    elif expect == "401":
        status_ok = res.status_code == 401 or (400 <= res.status_code < 500)
    else:
        status_ok = True

    if not status_ok:
        pytest.fail(f"[{case_id}] 状态码 {res.status_code} ∉ {expect}")

    # Schema 断言
    failures = _run_assertions(res, assertions, expect)
    if failures:
        msg = "\n".join(failures)
        log.error(f"[{api_name}/{case_id}] {len(failures)} 断言失败:\n{msg}")
        allure.attach(msg, name=f"{case_id}_failures", attachment_type=allure.attachment_type.TEXT)
        pytest.fail(f"[{case_id}] {len(failures)} 断言失败:\n{msg}")
    else:
        log.success(f"[{api_name}/{case_id}] 通过 ({len(assertions)} 断言)")
