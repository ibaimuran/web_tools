"""
JSON 测试用例导出工具
将 YAML 测试用例格式化为结构化 JSON，便于与其他系统集成
"""
import json
import os
from collections import Counter
from datetime import datetime
from typing import Optional

import yaml
from utils.log_util import log


def yaml_to_json(
    yaml_path: str,
    output_path: Optional[str] = None,
    pretty: bool = True,
) -> str:
    """将 YAML 测试用例文件转换为 JSON 格式"""
    if not os.path.exists(yaml_path):
        log.error(f"YAML 文件不存在: {yaml_path}")
        return ""

    with open(yaml_path, "r", encoding="utf-8") as f:
        data = yaml.safe_load(f)

    export_data = {
        "exported_at": datetime.now().isoformat(),
        "source_file": os.path.basename(yaml_path),
        **data,
    }

    if isinstance(data, dict):
        cases = data.get("test_cases", [])
        export_data["total_cases"] = len(cases)
        export_data["summary"] = _build_summary(cases)

    if output_path is None:
        output_path = f"{os.path.splitext(yaml_path)[0]}.json"

    os.makedirs(os.path.dirname(output_path) or ".", exist_ok=True)

    with open(output_path, "w", encoding="utf-8") as f:
        if pretty:
            json.dump(export_data, f, ensure_ascii=False, indent=2)
        else:
            json.dump(export_data, f, ensure_ascii=False)

    log.success(f"JSON 测试用例已导出: {output_path} (共 {export_data.get('total_cases', 0)} 个用例)")
    return output_path


def _build_summary(cases: list) -> dict:
    """构建测试用例摘要统计"""
    summary: dict = {
        "total": len(cases),
        "by_severity": dict(Counter(
            c.get("severity", "unknown") for c in cases if isinstance(c, dict)
        )),
        "by_status": {},
        "by_method": dict(Counter(
            c.get("method", "GET") for c in cases if isinstance(c, dict)
        )),
        "assertion_types": Counter(),
    }

    for c in cases:
        if not isinstance(c, dict):
            continue
        exp = c.get("expected", {})
        if isinstance(exp, dict):
            code = str(exp.get("status_code", "?"))
            summary["by_status"][code] = summary["by_status"].get(code, 0) + 1
            for a in exp.get("assertions", []):
                if isinstance(a, dict):
                    summary["assertion_types"][a.get("type", "?")] += 1

    summary["assertion_types"] = dict(summary["assertion_types"])
    return summary


def cases_to_json_string(cases: list, pretty: bool = True) -> str:
    """将测试用例列表直接序列化为 JSON 字符串"""
    data = {
        "total_cases": len(cases),
        "exported_at": datetime.now().isoformat(),
        "test_cases": cases,
    }
    if pretty:
        return json.dumps(data, ensure_ascii=False, indent=2)
    return json.dumps(data, ensure_ascii=False)
