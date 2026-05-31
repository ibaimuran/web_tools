"""
Schema 驱动接口测试 — AI 生成场景，代码自动断言
"""
import pytest
from tests.yaml_runner import run_yaml_case


class TestApi:
    @pytest.mark.yaml_driven
    def test_yaml_case(self, yaml_case: dict):
        run_yaml_case(yaml_case)
