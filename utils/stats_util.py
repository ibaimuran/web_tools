"""
测试用例统计 — 单文件统计 + 跨接口汇总
"""
import json
import os
from collections import Counter
from dataclasses import dataclass, field

import yaml
from utils.log_util import log


@dataclass
class TestCaseStats:
    total: int = 0
    by_severity: Counter = field(default_factory=Counter)
    by_expected_status: Counter = field(default_factory=Counter)
    by_story: Counter = field(default_factory=Counter)
    detail: list[dict] = field(default_factory=list)


def count_test_cases(yaml_path: str) -> TestCaseStats:
    """统计单个 YAML 文件的测试用例"""
    if not os.path.exists(yaml_path):
        return TestCaseStats()
    with open(yaml_path, "r", encoding="utf-8") as f:
        data = yaml.safe_load(f)
    cases = data.get("test_cases", []) if isinstance(data, dict) else []
    stats = TestCaseStats(total=len(cases))
    for tc in cases:
        if not isinstance(tc, dict):
            continue
        stats.by_severity[tc.get("severity", "normal")] += 1
        exp = tc.get("expected", {})
        if isinstance(exp, dict):
            stats.by_expected_status[str(exp.get("status_code", "?"))] += 1
        stats.by_story[tc.get("story", "?")] += 1
        stats.detail.append({
            "id": tc.get("id"),
            "name": tc.get("name"),
            "severity": tc.get("severity"),
            "expected_status": exp.get("status_code") if isinstance(exp, dict) else None,
        })
    return stats


def print_stats_report(stats: TestCaseStats):
    if stats.total == 0:
        return
    log.info(
        f"  用例: {stats.total} | "
        f"严重级: {dict(stats.by_severity)} | "
        f"状态码: {dict(stats.by_expected_status)}"
    )


def count_all_from_json(json_path: str) -> dict:
    """从 jsonplaceholder_apis.json 统计所有接口的预期用例数"""
    with open(json_path, "r", encoding="utf-8") as f:
        data = json.load(f)
    return {
        api["name"]: {
            "display_name": api["display_name"],
            "expected_cases": api.get("expected_cases", 0),
            "base_url": api["base_url"],
        }
        for api in data.get("apis", [])
    }
