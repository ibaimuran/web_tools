"""
run.py — 6阶段全自动接口测试流水线

  1) 读取 apis/jsonplaceholder_apis.json
  2) AI 生成 YAML + Excel + JSON
  3) 统计汇总
  4) 评审
  5) pytest 一次执行所有接口
  6) Allure 报告

用法: python run.py [--api weather] [--skip-gen]
"""
import argparse
import json
import os
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path

from utils.log_util import log, RUN_ID, LOG_FILE

BASE_DIR = Path(__file__).resolve().parent
ALLURE_RESULTS = BASE_DIR / "allure-results"
ALLURE_REPORT = BASE_DIR / "allure-report"
APIS_JSON = BASE_DIR / "apis" / "jsonplaceholder_apis.json"
TEST_CASES_DIR = BASE_DIR / "tests" / "test_cases"
EXPORTS_DIR = BASE_DIR / "tests" / "exports"

TEST_CASES_DIR.mkdir(parents=True, exist_ok=True)
EXPORTS_DIR.mkdir(parents=True, exist_ok=True)


def _load_apis() -> list[dict]:
    with open(APIS_JSON, "r", encoding="utf-8") as f:
        return json.load(f).get("apis", [])


def _find_allure() -> str:
    for cmd in ("allure", "allure.bat", "allure.cmd"):
        if shutil.which(cmd):
            return cmd
    return "allure.bat"


def _count_yaml(yaml_path: Path) -> int:
    if not yaml_path.exists():
        return 0
    import yaml
    with open(yaml_path, "r", encoding="utf-8") as f:
        data = yaml.safe_load(f)
    return len(data.get("test_cases", [])) if isinstance(data, dict) else 0


# ==================== 阶段 ====================

def stage_generate(apis: list[dict]) -> dict[str, int]:
    """阶段2: AI为每个接口生成YAML+Excel+JSON"""
    from tests.generate_test_case import generate_test_case
    results: dict[str, int] = {}
    for api in apis:
        name = api["name"]
        log.info(f"\n{'─'*50}\n  [{name}] {api['display_name']}\n{'─'*50}")
        ok = generate_test_case(name)
        results[name] = _count_yaml(TEST_CASES_DIR / f"{name}.yaml") if ok else 0
    return results


def stage_stats(apis: list[dict], case_counts: dict[str, int]):
    """阶段3: 统计"""
    total = sum(case_counts.values())
    expected = sum(a.get("expected_cases", 0) for a in apis)
    log.info("=" * 55)
    log.info("  测试用例统计")
    log.info("=" * 55)
    for api in apis:
        n = api["name"]
        a_cnt = case_counts.get(n, 0)
        e_cnt = api.get("expected_cases", 0)
        pct = f"{a_cnt / e_cnt * 100:.0f}%" if e_cnt else "N/A"
        bar = "#" * min(a_cnt, 40)
        log.info(f"  [{n}] {a_cnt}/{e_cnt} ({pct}) {bar}")
    log.info(f"  总计: {total} | 预期: {expected} | 接口: {len(apis)}")
    log.info("=" * 55)

    stats = {
        "total": total, "expected": expected, "apis": len(apis),
        "per_api": {a["name"]: case_counts.get(a["name"], 0) for a in apis},
        "exported_at": datetime.now().isoformat(),
    }
    stats_path = EXPORTS_DIR / "stats.json"
    with open(stats_path, "w", encoding="utf-8") as f:
        json.dump(stats, f, ensure_ascii=False, indent=2)
    log.info(f"  汇总: {stats_path}")


def stage_review(apis: list[dict]):
    """阶段4: 评审"""
    from utils.review_util import test_reviewer
    scores: list[int] = []
    for api in apis:
        yp = TEST_CASES_DIR / f"{api['name']}.yaml"
        if not yp.exists():
            continue
        log.info(f"  评审 [{api['name']}]...")
        with open(yp, "r", encoding="utf-8") as f:
            scores.append(test_reviewer.review(f.read(), str(yp)).score)
    if scores:
        avg = sum(scores) / len(scores)
        log.info(f"  平均评分: {avg:.0f}/100 ({len(scores)}接口)")


def stage_pytest_all() -> int:
    """阶段5: 一次pytest执行所有接口"""
    shutil.rmtree(ALLURE_RESULTS, ignore_errors=True)
    shutil.rmtree(ALLURE_REPORT, ignore_errors=True)

    env = os.environ.copy()
    env["AI_API_PROJECT_CURRENT_API"] = "__all__"

    log.info("  pytest 执行所有接口...")
    return subprocess.run(
        [sys.executable, "-m", "pytest",
         "--alluredir", str(ALLURE_RESULTS), "--clean-alluredir",
         "-v", "--tb=line"],
        capture_output=False, text=True, env=env,
    ).returncode


def stage_report(allure_cmd: str):
    """阶段6: 生成Allure报告"""
    log.info("  生成 Allure 报告...")
    gen = subprocess.run(
        [allure_cmd, "generate", str(ALLURE_RESULTS), "-o", str(ALLURE_REPORT), "--clean"],
        shell=(sys.platform == "win32"), capture_output=True, text=True,
    )
    if gen.returncode == 0:
        log.success("  报告生成成功，打开浏览器...")
        subprocess.Popen(
            [allure_cmd, "open", str(ALLURE_REPORT)],
            shell=(sys.platform == "win32"),
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
    else:
        log.error(f"  Allure 失败: {gen.stderr}")


# ==================== 主入口 ====================

def main():
    os.chdir(BASE_DIR)

    parser = argparse.ArgumentParser(description="AI多接口自动化测试平台")
    parser.add_argument("--api", type=str, default=None, help="指定单个接口名称")
    parser.add_argument("--skip-gen", action="store_true", help="跳过AI生成阶段")
    args = parser.parse_args()

    all_apis = _load_apis()
    if args.api:
        all_apis = [a for a in all_apis if a["name"] == args.api]
        if not all_apis:
            log.error(f"未知接口: {args.api}")
            return

    log.info("=" * 55)
    log.info(f"  Run ID: {RUN_ID}")
    log.info(f"  日志文件: {LOG_FILE}")
    log.info(f"  接口数: {len(all_apis)} → {[a['name'] for a in all_apis]}")
    log.info("=" * 55)

    # 2. AI生成
    case_counts: dict[str, int] = {}
    if args.skip_gen:
        log.info("[2/6] 跳过AI生成")
        for a in all_apis:
            yp = TEST_CASES_DIR / f"{a['name']}.yaml"
            case_counts[a["name"]] = _count_yaml(yp)
    else:
        log.info("[2/6] AI 生成 YAML+Excel+JSON...")
        case_counts = stage_generate(all_apis)

    # 3. 统计
    log.info("[3/6] 统计...")
    stage_stats(all_apis, case_counts)

    # 4. 评审
    log.info("[4/6] 评审...")
    stage_review(all_apis)

    # 5. pytest
    log.info("[5/6] pytest 一次执行所有接口...")
    rc = stage_pytest_all()
    if rc == 0:
        log.success("全部通过")
    else:
        log.warning(f"存在失败 (退出码 {rc})")

    # 6. Allure 报告
    log.info("[6/6] Allure 报告...")
    stage_report(_find_allure())

    log.info("=" * 55)
    log.info("  完成")
    log.info("=" * 55)


if __name__ == "__main__":
    main()
