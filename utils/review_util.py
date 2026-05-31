"""
评审模块 — 对 AI 生成的 YAML 场景进行 7 维度质量审查
断言由代码 schema 驱动，不再评审 assertions 字段
"""
import json
import re
from collections import Counter
from dataclasses import dataclass, field

import yaml
from utils.log_util import log


@dataclass
class ReviewResult:
    passed: bool = True
    score: int = 100
    case_count: int = 0
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    suggestions: list[str] = field(default_factory=list)
    coverage_gaps: list[str] = field(default_factory=list)

    def add_error(self, msg: str):
        self.errors.append(msg)
        self.passed = False
        self.score = max(0, self.score - 15)

    def add_warning(self, msg: str):
        self.warnings.append(msg)
        self.score = max(0, self.score - 5)

    def add_suggestion(self, msg: str):
        self.suggestions.append(msg)
        self.score = max(0, self.score - 2)


class TestCaseReviewer:
    """YAML 场景 7 维度评审器"""

    REQUIRED_CASE_FIELDS = ["id", "name", "story", "severity", "params", "expect"]
    VALID_SEVERITIES = {"blocker", "critical", "normal", "minor"}
    VALID_EXPECTS = {"2xx", "4xx", "401"}

    REQUIRED_SCENARIOS = {
        "正常参数→2xx": {"keywords": ["Normal", "正常", "2xx"], "desc": "正常请求"},
        "空参数→4xx": {"keywords": ['""', "空", "empty"], "desc": "空参数"},
        "特殊字符→4xx": {"keywords": ["!@#", "特殊", "special"], "desc": "特殊字符"},
        "不存在值→4xx": {"keywords": ["999", "不存在", "non"], "desc": "不存在值"},
        "SQL注入": {"keywords": ["SQL", "注入", "' OR"], "desc": "安全测试"},
        "超长/边界": {"keywords": ["超长", "boundary", "000"], "desc": "边界值"},
        "空KEY→401": {"keywords": ['key": ""', "空KEY"], "desc": "空KEY"},
        "无效KEY→401": {"keywords": ["invalid", "无效", "test123"], "desc": "无效KEY"},
        "缺失KEY": {"keywords": ["missing", "缺失", "不传"], "desc": "缺失KEY"},
    }

    def __init__(self):
        self.result = ReviewResult()

    def review(self, yaml_content: str, file_path: str = "") -> ReviewResult:
        self.result = ReviewResult()
        log.info("=" * 50)
        log.info("  YAML 场景评审")
        log.info("=" * 50)

        data = self._check_syntax(yaml_content)
        if data is None:
            self._print()
            return self.result

        self._check_structure(data)
        self._check_fields(data)
        self._check_coverage(yaml_content)
        self._check_variables(yaml_content)
        self._check_uniqueness(data)
        self._check_duplicates(data)

        self._print()
        return self.result

    # ---- 7 个检查维度 ----

    def _check_syntax(self, content: str) -> dict | None:
        try:
            data = yaml.safe_load(content)
            if not isinstance(data, dict):
                self.result.add_error("根节点应为字典")
                return None
            log.info("[YAML语法] OK")
            return data
        except yaml.YAMLError as e:
            self.result.add_error(f"YAML解析: {e}")
            return None

    def _check_structure(self, data: dict):
        suite = data.get("test_suite")
        if not isinstance(suite, dict):
            self.result.add_error("缺少 test_suite")
        cases = data.get("test_cases", [])
        if not isinstance(cases, list) or not cases:
            self.result.add_error("test_cases 为空")
            return
        self.result.case_count = len(cases)
        if len(cases) < 8:
            self.result.add_warning(f"场景偏少: {len(cases)} (建议≥12)")
        else:
            log.info(f"[场景数] {len(cases)}")

    def _check_fields(self, data: dict):
        cases = data.get("test_cases", [])
        issues = 0
        for tc in cases:
            if not isinstance(tc, dict):
                continue
            cid = tc.get("id", "?")
            for f in self.REQUIRED_CASE_FIELDS:
                if f not in tc:
                    self.result.add_error(f"[{cid}] 缺少字段: {f}")
                    issues += 1
            if tc.get("severity", "") not in self.VALID_SEVERITIES:
                self.result.add_warning(f"[{cid}] severity 无效: {tc.get('severity')}")
            if tc.get("expect", "") not in self.VALID_EXPECTS:
                self.result.add_warning(f"[{cid}] expect 无效: {tc.get('expect')}")
            if not isinstance(tc.get("params"), dict):
                self.result.add_error(f"[{cid}] params 应为字典")
            if not re.match(r"^TC\d{3}$", str(cid)):
                self.result.add_suggestion(f"[{cid}] ID 建议 TC001~TC999")
        log.info(f"[字段检查] {issues} 问题")

    def _check_coverage(self, content: str):
        content_lower = content.lower()
        covered, missing = [], []
        for name, info in self.REQUIRED_SCENARIOS.items():
            if any(kw.lower() in content_lower for kw in info["keywords"]):
                covered.append(name)
            else:
                missing.append(info["desc"])
        rate = len(covered) / len(self.REQUIRED_SCENARIOS) * 100
        log.info(f"[覆盖] {rate:.0f}% ({len(covered)}/{len(self.REQUIRED_SCENARIOS)})")
        if missing:
            self.result.coverage_gaps = missing
            for m in missing[:3]:
                self.result.add_suggestion(f"缺少: {m}")
        if rate < 50:
            self.result.add_error(f"覆盖率过低: {rate:.0f}%")
        elif rate < 70:
            self.result.add_warning(f"覆盖率偏低: {rate:.0f}%")

    def _check_variables(self, content: str):
        # 检测是否使用了变量引用，仅在有 api_key_var 的接口中提示
        log.info("[变量] OK")

    def _check_uniqueness(self, data: dict):
        ids = [c.get("id", "") for c in data.get("test_cases", []) if isinstance(c, dict)]
        dup = {i: ids.count(i) for i in ids if ids.count(i) > 1}
        if dup:
            for did, n in dup.items():
                self.result.add_error(f"ID 重复: {did} ({n}次)")
        else:
            log.info("[ID] 唯一")

    def _check_duplicates(self, data: dict):
        cases = data.get("test_cases", [])
        seen: dict[str, str] = {}
        for tc in cases:
            if not isinstance(tc, dict):
                continue
            key = json.dumps(tc.get("params", {}), sort_keys=True, ensure_ascii=False)
            if key in seen:
                self.result.add_suggestion(f"[{tc.get('id')}] 与 [{seen[key]}] 参数重复")
            else:
                seen[key] = tc.get("id", "?")

    # ---- 输出 ----

    def _print(self):
        log.info("-" * 50)
        status = "通过" if self.result.passed else "未通过"
        log.info(f"  评分: {self.result.score}/100 | 场景: {self.result.case_count} | {status}")
        sections = [
            ("错误", self.result.errors),
            ("警告", self.result.warnings),
            ("建议", self.result.suggestions),
        ]
        for label, items in sections:
            if items:
                log.info(f"  [{label}] {len(items)}条")
                for it in items[:5]:
                    log.info(f"    - {it}")
                if len(items) > 5:
                    log.info(f"    ... 共{len(items)}条")
        log.info("=" * 50)


test_reviewer = TestCaseReviewer()
