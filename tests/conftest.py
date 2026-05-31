"""
conftest — 从 tests/test_cases/*.yaml 动态加载所有接口场景
"""
import glob
import os
from pathlib import Path

import pytest
from tests.yaml_runner import load_yaml_cases


def _get_yaml_paths() -> list[str]:
    env = os.environ.get("AI_API_PROJECT_CURRENT_API", "__all__")
    d = Path(__file__).parent / "test_cases"
    if env == "__all__":
        return sorted(glob.glob(str(d / "*.yaml")))
    p = d / f"{env}.yaml"
    return [str(p)] if p.exists() else []


def pytest_generate_tests(metafunc):
    if "yaml_case" not in metafunc.fixturenames:
        return
    all_cases: list[dict] = []
    for yp in _get_yaml_paths():
        api = os.path.splitext(os.path.basename(yp))[0]
        for c in load_yaml_cases(yp):
            c["_api_name"] = api
            all_cases.append(c)
    if not all_cases:
        pytest.skip("无YAML场景")
    ids = [f"{c.get('_api_name')}/{c.get('id')}_{c.get('name', '')[:30]}" for c in all_cases]
    metafunc.parametrize("yaml_case", all_cases, ids=ids)


def pytest_sessionstart(session):
    paths = _get_yaml_paths()
    total = sum(len(load_yaml_cases(p)) for p in paths)
    print(f"\n  APIs: {len(paths)} | Scenarios: {total}")