"""
Schema 驱动接口测试 — AI 生成场景，代码自动断言
"""
import pytest
from tests.yaml_runner import run_yaml_case


class TestApi:
    @pytest.mark.yaml_driven
    def test_yaml_case(self, yaml_case: dict):
        """执行单个 YAML 场景：参数由 conftest 动态注入"""
        run_yaml_case(yaml_case)
