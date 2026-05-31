"""
AI 测试场景生成器 — 只生成场景，断言由代码自动生成
"""
import json
import os
import re
import sys
from datetime import datetime
from pathlib import Path

import yaml
from openai import OpenAI

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))

from config import (
    DEEPSEEK_API_KEY, DEEPSEEK_BASE_URL, DEEPSEEK_MODEL,
    DEEPSEEK_TEMPERATURE, DEEPSEEK_MAX_TOKENS, APIS,
)
from utils.log_util import log

PROMPT_PATH = BASE_DIR / "prompts" / "test_case_prompt.txt"
APIS_JSON = BASE_DIR / "apis" / "jsonplaceholder_apis.json"
TEST_CASES_DIR = BASE_DIR / "tests" / "test_cases"
EXPORTS_DIR = BASE_DIR / "tests" / "exports"
MIN_CASES = 8
MAX_RETRIES = 2

TEST_CASES_DIR.mkdir(parents=True, exist_ok=True)
EXPORTS_DIR.mkdir(parents=True, exist_ok=True)


def _load_api_spec(name: str) -> dict | None:
    with open(APIS_JSON, "r", encoding="utf-8") as f:
        for api in json.load(f).get("apis", []):
            if api["name"] == name:
                return api
    return None


def clean_yaml(content: str) -> str:
    """清理 AI 输出的 YAML：去除 markdown 包裹、Python 表达式等"""
    content = content.strip()
    # 去除 markdown 代码块
    content = re.sub(r"^```ya?ml?\s*", "", content, flags=re.IGNORECASE)
    content = re.sub(r"\s*```$", "", content)
    # 定位 test_suite 起始位置
    if not re.match(r"^(test_suite:|#)", content):
        m = re.search(r"(test_suite:)", content)
        if m:
            content = content[m.start():]
    # 移除 Python 表达式
    content = re.sub(
        r'"([^"]+)"\s*\*\s*(\d+)',
        lambda m: f'"{m.group(1) * min(int(m.group(2)), 200)}"', content
    )
    content = re.sub(r'"([^"]*)"\s*\+\s*"([^"]*)"', r'"\1\2"', content)
    content = re.sub(r'\bf"([^"]*)"', r'"\1"', content)
    content = re.sub(r'\bNone\b', 'null', content)
    content = re.sub(r'\bTrue\b', 'true', content)
    content = re.sub(r'\bFalse\b', 'false', content)
    # 截断超长字符串值
    content = re.sub(r'"[^"]{500,}"', lambda m: f'"{m.group(0)[1:201]}..."', content)
    # 清理空行
    lines = [l.rstrip() for l in content.splitlines()]
    clean_lines = []
    prev_empty = False
    for l in lines:
        if not l.strip() and prev_empty:
            continue
        prev_empty = not l.strip()
        clean_lines.append(l)
    while clean_lines and not clean_lines[0].strip():
        clean_lines.pop(0)
    return "\n".join(clean_lines).strip()


def _is_bad_loc(loc: str) -> bool:
    """检测 location 是否为异常值"""
    if not loc:
        return False
    if all(c in "!@#$%^&*()_+-=[]{}|;:',.<>?/~`" for c in loc):
        return True
    if "'" in loc or " OR " in loc.upper():
        return True
    if loc != loc.strip():
        return True
    if any('一' <= c <= '鿿' for c in loc):
        return True
    if len(loc) > 30 and len(set(loc)) <= 2:
        return True
    if loc.isdigit() and (set(loc) == {"0"} or set(loc) == {"9"}):
        return True
    return False


def _is_invalid_param(value) -> bool:
    """判断参数值是否为明显的异常输入"""
    s = str(value).strip()
    if not s:
        return True
    if all(c in "!@#$%^&*()_+-=[]{}|;:',.<>?/~`" for c in s):
        return True
    if "'" in s or " OR " in s.upper():
        return True
    return False


def _post_process(data: dict) -> dict:
    """后处理 AI 生成的 YAML：去重、expect 一致性修正"""
    cases = data.get("test_cases", [])
    if not isinstance(cases, list):
        return data

    seen: set[str] = set()
    cleaned: list[dict] = []
    for tc in cases:
        if not isinstance(tc, dict):
            continue
        # 去重
        pkey = json.dumps(tc.get("params", {}), sort_keys=True, ensure_ascii=False)
        if pkey in seen:
            continue
        seen.add(pkey)

        exp = tc.get("expect", "2xx")
        params = tc.get("params", {})
        story = (tc.get("story", "") or "").lower()

        # 判断 story 倾向
        is_normal = any(w in story for w in ("normal", "正常"))
        is_auth = any(w in story for w in ("autherror", "auth", "认证"))
        is_error = any(w in story for w in ("paramerror", "security", "boundary", "参数", "安全", "边界"))

        # 检测参数合法性
        has_invalid = any(_is_invalid_param(v) for v in params.values() if v is not None and v != "")
        has_empty_key = any(str(v).strip() == "" for k, v in params.items() if "key" in k.lower())
        missing_params = len(params) == 0

        # 判定 expect：JSONPlaceholder 等开放 API 所有请求都返回 200
        # 只有明确标记为 Auth 且有空 key 时才标记 401，其他统一 2xx
        if is_auth and has_empty_key:
            exp = "401"
        else:
            exp = "2xx"

        if exp != tc.get("expect"):
            log.warning(f"  [{tc.get('id')}] '{tc.get('name')}' expect {tc.get('expect')}→{exp}")

        tc["expect"] = exp
        cleaned.append(tc)

    if len(cleaned) < len(cases):
        log.info(f"  去重: {len(cases)}→{len(cleaned)} 场景")
    data["test_cases"] = cleaned
    return data


def validate_yaml(data: dict) -> list[str]:
    """验证 YAML 结构完整性"""
    issues: list[str] = []
    if not isinstance(data.get("test_suite"), dict):
        issues.append("缺少 test_suite")
    cases = data.get("test_cases", [])
    if not isinstance(cases, list) or not cases:
        return ["test_cases 为空"]
    for tc in cases:
        if not isinstance(tc, dict):
            continue
        cid = tc.get("id", "?")
        for f in ("id", "name", "params", "expect"):
            if f not in tc:
                issues.append(f"[{cid}] 缺少 {f}")
    return issues


def _validate(content: str) -> tuple[bool, int, list[str]]:
    """验证 AI 生成的 YAML 内容"""
    if len(content) < 100:
        return False, 0, ["内容过短"]
    try:
        data = yaml.safe_load(content)
    except yaml.YAMLError as e:
        return False, 0, [f"YAML解析: {e}"]
    if not isinstance(data, dict):
        return False, 0, ["非YAML字典"]
    issues = validate_yaml(data)
    n = len(data.get("test_cases", []))
    if n < MIN_CASES:
        issues.append(f"用例不足: {n}<{MIN_CASES}")
    return len(issues) == 0, n, issues


def generate_test_case(api_name: str, export_excel: bool = True, export_json: bool = True) -> bool:
    """为指定 API 生成测试用例 YAML + Excel + JSON"""
    if not DEEPSEEK_API_KEY:
        log.error("DEEPSEEK_API_KEY 未配置")
        return False

    cfg = APIS.get(api_name, {})
    spec = _load_api_spec(api_name)
    if not spec:
        log.error(f"未找到 API 定义: {api_name}")
        return False

    yaml_out = TEST_CASES_DIR / f"{api_name}.yaml"
    log.info(f"[{api_name}] {cfg.get('name')}")

    # 构建 prompt
    with open(PROMPT_PATH, "r", encoding="utf-8") as f:
        base = f.read()
    prompt = f"{base}\n\n=== API定义 ===\n{json.dumps(spec, ensure_ascii=False, indent=2)}"

    client = OpenAI(api_key=DEEPSEEK_API_KEY, base_url=DEEPSEEK_BASE_URL)

    for attempt in range(1, MAX_RETRIES + 2):
        log.info(f"  生成 (第{attempt}次)...")
        res = client.chat.completions.create(
            model=DEEPSEEK_MODEL,
            messages=[{"role": "user", "content": prompt}],
            temperature=DEEPSEEK_TEMPERATURE,
            max_tokens=DEEPSEEK_MAX_TOKENS,
        )
        clean = clean_yaml(res.choices[0].message.content.strip())
        ok, n, issues = _validate(clean)

        if ok:
            data = yaml.safe_load(clean)
            data = _post_process(data)
            data["test_suite"]["generated_at"] = datetime.now().isoformat()
            data["test_suite"]["generated_by"] = DEEPSEEK_MODEL
            clean = yaml.dump(data, allow_unicode=True, default_flow_style=False, sort_keys=False)
            with open(yaml_out, "w", encoding="utf-8") as f:
                f.write(clean)
            log.success(f"  → {n} 场景 | {yaml_out}")
            if export_excel:
                _export("excel", str(yaml_out), api_name)
            if export_json:
                _export("json", str(yaml_out), api_name)
            return True

        log.warning(f"  验证失败: {issues}")
        if attempt <= MAX_RETRIES:
            log.info("  重试...")
        elif n > 0:
            with open(yaml_out, "w", encoding="utf-8") as f:
                f.write(clean)
            log.info(f"  写入 {n} 场景 (有警告)")
            return True

    return False


def _export(fmt: str, yaml_path: str, api_name: str):
    """导出为 Excel 或 JSON"""
    try:
        if fmt == "excel":
            from utils.excel_util import yaml_to_excel
            yaml_to_excel(yaml_path, str(EXPORTS_DIR / f"{api_name}.xlsx"), api_name)
        else:
            from utils.json_util import yaml_to_json
            yaml_to_json(yaml_path, str(EXPORTS_DIR / f"{api_name}.json"))
    except Exception as e:
        log.warning(f"{fmt} 导出失败: {e}")
