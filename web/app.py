"""
AI测试平台 — 接口测试 + 需求转用例
"""
import json
import os
import queue
import secrets
import shutil
import subprocess
import sys
import threading
import uuid
import zipfile
from dataclasses import dataclass
from datetime import datetime
from io import BytesIO
from pathlib import Path

from flask import Flask, request, jsonify, render_template, Response, send_file, session

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))
from config import DEEPSEEK_API_KEY as _CFG_DEEPSEEK_KEY

app = Flask(__name__)
app.secret_key = secrets.token_hex(32)
SESSIONS_DIR = BASE_DIR / "sessions"
SESSIONS_DIR.mkdir(parents=True, exist_ok=True)


@dataclass
class SP:
    """Session paths — 在请求线程中创建，传递给后台线程避免 Flask session 上下文问题"""
    sid: str
    root: Path
    apis_json: Path
    tc_dir: Path
    exp_dir: Path
    tests_dir: Path
    logs_dir: Path


def _ensure_dir(p: Path) -> Path:
    p.mkdir(parents=True, exist_ok=True)
    return p


def _get_sp() -> SP:
    if "sid" not in session:
        session["sid"] = uuid.uuid4().hex[:12]
    sid = session["sid"]
    root = _ensure_dir(SESSIONS_DIR / sid)
    return SP(
        sid=sid, root=root,
        apis_json=_ensure_dir(root / "apis") / "jsonplaceholder_apis.json",
        tc_dir=_ensure_dir(root / "test_cases"),
        exp_dir=_ensure_dir(root / "exports"),
        tests_dir=_ensure_dir(root / "tests"),
        logs_dir=_ensure_dir(root / "logs"),
    )


def _count_yaml(p: Path) -> int:
    if not p.exists(): return 0
    import yaml
    with open(p, "r", encoding="utf-8") as f:
        data = yaml.safe_load(f)
    return len(data.get("test_cases", [])) if isinstance(data, dict) else 0


def _find_allure() -> str:
    for cmd in ("allure", "allure.bat", "allure.cmd"):
        if (p := shutil.which(cmd)): return p
    return "allure"


def _sse(worker_fn, *args) -> Response:
    q: queue.Queue = queue.Queue()
    threading.Thread(target=worker_fn, args=(q, *args), daemon=True).start()

    def stream():
        while True:
            try:
                evt = q.get(timeout=0.5)
                yield f"data: {json.dumps(evt, ensure_ascii=False)}\n\n"
                if evt.get("type") in ("complete", "error"): break
            except queue.Empty:
                yield f"data: {json.dumps({'type': 'heartbeat'})}\n\n"

    return Response(stream(), mimetype="text/event-stream",
                    headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


# ==================== Upload ====================

@app.route("/api/apis/upload", methods=["POST"])
def api_apis_upload():
    file = request.files.get("file")
    if not file: return jsonify({"ok": False, "error": "未选择接口文档"}), 400
    if not (file.filename or "").endswith(".json"):
        return jsonify({"ok": False, "error": "仅支持 JSON 格式"}), 400
    try:
        data = json.loads(file.read())
    except json.JSONDecodeError as e:
        return jsonify({"ok": False, "error": f"JSON 解析失败: {e}"}), 400
    if not isinstance(data.get("apis"), list) or not data["apis"]:
        return jsonify({"ok": False, "error": "格式错误: 缺少 'apis' 数组"}), 400
    for i, api in enumerate(data["apis"]):
        if "name" not in api: return jsonify({"ok": False, "error": f"第 {i+1} 个 API 缺少 'name'"}), 400
        if "base_url" not in api: return jsonify({"ok": False, "error": f"API '{api['name']}' 缺少 'base_url'"}), 400

    sp = _get_sp()
    sp.apis_json.write_text(json.dumps(data, ensure_ascii=False, indent=2), "utf-8")
    return jsonify({"ok": True, "api_count": len(data["apis"]),
                    "names": [a["name"] for a in data["apis"]]})


@app.route("/api/apis/list", methods=["GET"])
def api_apis_list():
    sp = _get_sp()
    if not sp.apis_json.exists(): return jsonify({"ok": False, "error": "未上传接口文档"}), 404
    data = json.loads(sp.apis_json.read_text("utf-8"))
    apis = data.get("apis", [])
    return jsonify({"ok": True, "api_count": len(apis), "apis": [
        {"name": a["name"], "display_name": a.get("display_name", a["name"]),
         "base_url": a.get("base_url", ""), "method": a.get("method", "GET"),
         "expected_cases": a.get("expected_cases", 0)} for a in apis]})


# ==================== Requirements → Test Cases ====================

@app.route("/api/req/generate", methods=["POST"])
def api_req_generate():
    if not _CFG_DEEPSEEK_KEY:
        return jsonify({"ok": False, "error": "DeepSeek API Key 未配置"}), 400

    sp = _get_sp()
    req_dir = _ensure_dir(sp.root / "requirements")

    # Save requirements PDF
    req_file = request.files.get("req")
    if not req_file or not req_file.filename:
        return jsonify({"ok": False, "error": "请上传需求文档 (PDF)"}), 400
    req_text = ""
    if req_file.filename.endswith(".pdf"):
        try:
            from PyPDF2 import PdfReader
            reader = PdfReader(req_file)
            req_text = "\n".join(page.extract_text() or "" for page in reader.pages)
            if not req_text.strip():
                return jsonify({"ok": False, "error": "PDF 内容为空"}), 400
        except Exception as e:
            return jsonify({"ok": False, "error": f"PDF 解析失败: {e}"}), 400
    else:
        return jsonify({"ok": False, "error": "需求文档仅支持 PDF 格式"}), 400

    req_file.seek(0)
    (req_dir / "requirements.pdf").write_bytes(req_file.read())

    # Load skills from project dirs
    skills_parts = []
    for d, globs in [(BASE_DIR / "skills", ["*.md"]), (BASE_DIR / "rag", ["*.md", "*.txt"])]:
        if not d.exists(): continue
        for f in sorted(d.rglob("*")):
            if f.name in ("README.md", "LICENSE.txt") or f.suffix not in (".md", ".txt"):
                continue
            if f.suffix == ".md" and "*.md" not in globs:
                continue
            rel = str(f.relative_to(d))
            skills_parts.append(f"## {rel}\n\n{f.read_text('utf-8')}")
    skills_content = "\n\n".join(skills_parts)
    loaded = len(skills_parts)
    if loaded:
        app.logger.info(f"已加载 {loaded} 个 Skills 文件")

    def worker(q: queue.Queue):
        try:
            q.put({"type": "stage", "stage": "generate", "status": "running",
                   "message": f"AI 根据需求文档 + {loaded} 个 Skills 文件生成测试用例..."})
            # Use dedicated prompt for requirements-based test case generation
            prompt_path = BASE_DIR / "prompts" / "req_test_case_prompt.txt"
            base = prompt_path.read_text("utf-8") if prompt_path.exists() else ""
            prompt = (
                f"{base}\n\n"
                f"=== 测试技能与方法论 ===\n{skills_content}\n\n"
                f"=== 需求文档 ===\n{req_text}\n\n"
                "请综合以上测试技能和需求文档，生成完整、详尽的 YAML 格式测试用例。"
            )

            from openai import OpenAI
            import yaml
            from config import DEEPSEEK_API_KEY, DEEPSEEK_BASE_URL, DEEPSEEK_MODEL
            from tests.generate_test_case import clean_yaml
            client = OpenAI(api_key=DEEPSEEK_API_KEY, base_url=DEEPSEEK_BASE_URL)

            data = None
            for attempt in range(3):
                res = client.chat.completions.create(
                    model=DEEPSEEK_MODEL,
                    messages=[{"role": "user", "content": prompt}],
                    temperature=0.5, max_tokens=16000,
                )
                raw = res.choices[0].message.content.strip()
                finish = getattr(res.choices[0], 'finish_reason', 'unknown')
                if finish == 'length':
                    q.put({"type": "log", "message": f"输出被截断 (max_tokens=16000)，尝试修复..."})
                clean = clean_yaml(raw)
                try:
                    data = yaml.safe_load(clean)
                    if isinstance(data, dict) and data.get("test_cases"):
                        break
                except yaml.YAMLError as e:
                    q.put({"type": "log", "message": f"YAML 解析失败 (第{attempt+1}次): {str(e)[:100]}"})
                    if finish == 'length':
                        prompt += "\n\n上次输出被截断。请继续输出剩余测试用例，确保所有 YAML 格式完整。"
                    else:
                        prompt += f"\n\nYAML 语法错误: {e}\n请修正后重新输出。"
                data = None

            if not data:
                raise RuntimeError("AI 未能生成有效 YAML（已重试3次），请简化需求文档")

            # Only dedup by ID (not params — requirements-based cases have natural language steps)
            cases = data.get("test_cases", [])
            seen_ids = set()
            unique = []
            for tc in cases:
                if not isinstance(tc, dict): continue
                tid = tc.get("id", "")
                if tid and tid not in seen_ids:
                    seen_ids.add(tid)
                    unique.append(tc)
            data["test_cases"] = unique
            data["test_suite"]["generated_at"] = datetime.now().isoformat()
            data["test_suite"]["generated_by"] = DEEPSEEK_MODEL

            yaml_out = req_dir / "generated_test_cases.yaml"
            yaml_out.write_text(
                yaml.dump(data, allow_unicode=True, default_flow_style=False, sort_keys=False), "utf-8")

            n = len(data.get("test_cases", []))
            q.put({"type": "stage", "stage": "generate", "status": "done",
                   "message": f"生成完成：{n} 个场景", "case_count": n, "file": str(yaml_out)})
            q.put({"type": "complete", "case_count": n})
        except Exception as e:
            q.put({"type": "error", "message": str(e)})

    return _sse(worker)


@app.route("/api/req/download", methods=["GET"])
def api_req_download():
    sp = _get_sp()
    yf = sp.root / "requirements" / "generated_test_cases.yaml"
    if not yf.exists():
        return jsonify({"ok": False, "error": "请先生成测试用例"}), 404
    return send_file(yf, as_attachment=True, download_name="generated_test_cases.yaml")


# ==================== Auto Pipeline (upload → generate → review → test → report) ====================

@app.route("/api/pipeline/run", methods=["GET"])
def api_pipeline_run():
    sp = _get_sp()
    if not sp.apis_json.exists(): return jsonify({"ok": False, "error": "请先上传接口文档"}), 400
    if not _CFG_DEEPSEEK_KEY:
        return jsonify({"ok": False, "error": "DeepSeek API Key 未配置"}), 400

    apis = json.loads(sp.apis_json.read_text("utf-8")).get("apis", [])

    def worker(q: queue.Queue):
        try:
            # ---- Stage 1: Generate ----
            q.put({"type": "stage", "stage": "generate", "status": "running", "message": "AI 生成测试用例..."})
            case_counts = _do_generate(sp, apis, q)
            total = sum(case_counts.values())
            q.put({"type": "stage", "stage": "generate", "status": "done",
                   "message": f"生成完成：{total} 个场景", "case_counts": case_counts, "total": total})

            # ---- Stage 2: Review ----
            q.put({"type": "stage", "stage": "review", "status": "running", "message": "7 维度质量评审..."})
            review = _do_review(sp)
            avg = round(sum(r["score"] for r in review) / len(review)) if review else 0
            q.put({"type": "stage", "stage": "review", "status": "done",
                   "message": f"评审完成：平均 {avg}/100", "avg_score": avg, "results": review})

            # ---- Stage 3: Test ----
            q.put({"type": "stage", "stage": "test", "status": "running", "message": "执行 pytest..."})
            test_result = _do_test(sp, q)
            q.put({"type": "stage", "stage": "test", "status": "done",
                   "message": "全部通过" if test_result["passed"] else f"存在失败",
                   "passed": test_result["passed"], "returncode": test_result["returncode"]})

            # ---- Stage 4: Report ----
            q.put({"type": "stage", "stage": "report", "status": "running", "message": "生成 Allure 报告..."})
            report_ok = _do_report(sp)
            q.put({"type": "stage", "stage": "report", "status": "done",
                   "message": "报告生成成功" if report_ok else "报告生成失败", "report_ok": report_ok})

            # ---- Done ----
            q.put({"type": "complete", "total_cases": total,
                   "passed": test_result["passed"], "report_ok": report_ok})
        except Exception as e:
            q.put({"type": "error", "message": str(e)})

    return _sse(worker)


def _do_generate(sp: SP, apis: list, q: queue.Queue) -> dict:
    import tests.generate_test_case as gen_module
    orig_json, orig_tc, orig_exp = gen_module.APIS_JSON, gen_module.TEST_CASES_DIR, gen_module.EXPORTS_DIR
    gen_module.APIS_JSON = sp.apis_json
    gen_module.TEST_CASES_DIR = sp.tc_dir
    gen_module.EXPORTS_DIR = sp.exp_dir
    case_counts = {}
    try:
        from tests.generate_test_case import generate_test_case
        for i, api in enumerate(apis):
            name = api["name"]
            q.put({"type": "log", "message": f"[{i+1}/{len(apis)}] 生成 {name}..."})
            ok = generate_test_case(name)
            cnt = _count_yaml(sp.tc_dir / f"{name}.yaml") if ok else 0
            case_counts[name] = cnt
            q.put({"type": "log", "message": f"  [{name}] {'OK' if ok else 'FAIL'} → {cnt} 场景"})
        stats = {"total": sum(case_counts.values()),
                 "expected": sum(a.get("expected_cases", 0) for a in apis),
                 "apis": len(apis), "per_api": case_counts,
                 "generated_at": datetime.now().isoformat()}
        (sp.exp_dir / "stats.json").write_text(json.dumps(stats, ensure_ascii=False, indent=2), "utf-8")
    finally:
        gen_module.APIS_JSON, gen_module.TEST_CASES_DIR, gen_module.EXPORTS_DIR = orig_json, orig_tc, orig_exp
    return case_counts


def _do_review(sp: SP) -> list:
    yamls = sorted(sp.tc_dir.glob("*.yaml"))
    if not yamls: return []
    from utils.review_util import test_reviewer
    results = []
    for yp in yamls:
        r = test_reviewer.review(yp.read_text("utf-8"), str(yp))
        results.append({"api": yp.stem, "score": r.score, "passed": r.passed,
                        "case_count": r.case_count, "errors": r.errors,
                        "warnings": r.warnings, "suggestions": r.suggestions,
                        "coverage_gaps": r.coverage_gaps})
    return results


def _do_test(sp: SP, q: queue.Queue) -> dict:
    tests_dir = _ensure_dir(sp.tests_dir)
    # Copy test scripts only to tests_dir (copying to sp.root causes pytest
    # to load two conftest files → duplicate parametrization)
    for name in ("conftest.py", "test_api.py", "yaml_runner.py"):
        shutil.copy2(BASE_DIR / "tests" / name, tests_dir / name)
    dst_tc = tests_dir / "test_cases"
    if dst_tc.exists(): shutil.rmtree(dst_tc)
    if sp.tc_dir.exists(): shutil.copytree(sp.tc_dir, dst_tc)

    allure_results = _ensure_dir(sp.root / "allure-results")
    shutil.rmtree(allure_results, ignore_errors=True)
    allure_results.mkdir(parents=True, exist_ok=True)

    env = os.environ.copy()
    env["PYTHONPATH"] = str(BASE_DIR)
    env["AI_API_PROJECT_CURRENT_API"] = "__all__"

    proc = subprocess.run(
        [sys.executable, "-m", "pytest", str(tests_dir),
         "--alluredir", str(allure_results), "--clean-alluredir",
         "-v", "--tb=line", "-p", "no:warnings"],
        capture_output=True, text=True, env=env, cwd=str(sp.root), timeout=300,
    )
    # Save log
    log_file = sp.logs_dir / f"run_{datetime.now().strftime('%Y%m%d_%H%M%S')}.log"
    log_file.write_text(proc.stdout + "\n" + proc.stderr, encoding="utf-8")

    # Copy pytest scripts to exports (visible in tree + downloadable)
    for name in ("conftest.py", "test_api.py", "yaml_runner.py"):
        shutil.copy2(BASE_DIR / "tests" / name, sp.exp_dir / name)

    for line in proc.stdout.splitlines():
        if line.strip() and any(k in line for k in ("PASSED", "FAILED", "ERROR")):
            q.put({"type": "log", "message": line.strip()})

    return {"passed": proc.returncode == 0, "returncode": proc.returncode}


def _do_report(sp: SP) -> bool:
    results_dir = sp.root / "allure-results"
    report_dir = sp.root / "allure-report"
    if report_dir.exists(): shutil.rmtree(report_dir)
    if not results_dir.exists() or not list(results_dir.glob("*")): return False
    proc = subprocess.run(
        [_find_allure(), "generate", str(results_dir), "-o", str(report_dir), "--clean"],
        capture_output=True, text=True,
    )
    return proc.returncode == 0


# ==================== Downloads & Views ====================

@app.route("/api/files/tree", methods=["GET"])
def api_files_tree():
    sp = _get_sp()

    _keep = {"test_cases", "exports", "logs", "allure-report"}  # user-facing output dirs

    def build_tree(path: Path) -> dict:
        if path == sp.root:
            children = []
            for child in sorted(path.iterdir(), key=lambda p: (p.is_file(), p.name)):
                if child.is_dir() and child.name in _keep:
                    children.append(build_tree(child))
            return {"name": sp.sid, "type": "dir", "children": children}
        if path.is_file():
            return {"name": path.name, "type": "file", "size": path.stat().st_size,
                    "relpath": str(path.relative_to(sp.root)).replace("\\", "/")}
        children = []
        for child in sorted(path.iterdir(), key=lambda p: (p.is_file(), p.name)):
            children.append(build_tree(child))
        return {"name": path.name, "type": "dir", "children": children}

    tree = build_tree(sp.root)
    return jsonify({"ok": True, "tree": tree})


@app.route("/api/files/download-all", methods=["GET"])
def api_files_download_all():
    sp = _get_sp()
    buf = BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for d in ("test_cases", "exports", "logs", "allure-report"):
            dp = sp.root / d
            if dp.exists():
                for f in dp.rglob("*"):
                    if f.is_file():
                        zf.write(str(f), str(f.relative_to(sp.root)))
    buf.seek(0)
    return send_file(buf, mimetype="application/zip", as_attachment=True,
                     download_name=f"test_project_{sp.sid}.zip")


@app.route("/api/files/download/<path:relpath>", methods=["GET"])
def api_files_download(relpath):
    sp = _get_sp()
    fp = sp.root / relpath
    if not fp.exists() or not fp.is_relative_to(sp.root):
        return jsonify({"ok": False, "error": "文件不存在"}), 404
    return send_file(fp, as_attachment=True, download_name=fp.name)


@app.route("/api/logs/list-all", methods=["GET"])
def api_logs_list_all():
    sp = _get_sp()
    logs = []
    for lf in sorted(sp.logs_dir.glob("run_*.log"), reverse=True):
        logs.append({"name": lf.name, "size": lf.stat().st_size,
                     "modified": datetime.fromtimestamp(lf.stat().st_mtime).isoformat()})
    return jsonify({"ok": True, "logs": logs})


@app.route("/api/logs/view/<filename>", methods=["GET"])
def api_logs_view(filename):
    sp = _get_sp()
    lf = sp.logs_dir / filename
    if not lf.exists(): return jsonify({"ok": False, "error": "日志不存在"}), 404
    return jsonify({"ok": True, "content": lf.read_text("utf-8")})


@app.route("/api/logs/download/<filename>", methods=["GET"])
def api_logs_download(filename):
    sp = _get_sp()
    lf = sp.logs_dir / filename
    if not lf.exists(): return jsonify({"ok": False, "error": "日志不存在"}), 404
    return send_file(lf, as_attachment=True, download_name=filename)


@app.route("/api/report/status", methods=["GET"])
def api_report_status():
    sp = _get_sp()
    ok = (sp.root / "allure-report" / "index.html").exists()
    return jsonify({"ok": True, "exists": ok})


@app.route("/api/report/view/", defaults={"subpath": ""})
@app.route("/api/report/view/<path:subpath>")
def api_report_view(subpath):
    sp = _get_sp()
    d = sp.root / "allure-report"
    if not d.exists(): return "报告尚未生成", 404
    target = d / subpath if subpath else d / "index.html"
    return send_file(target) if target.exists() else ("文件不存在", 404)


@app.route("/api/report/download", methods=["GET"])
def api_report_download():
    sp = _get_sp()
    d = sp.root / "allure-report"
    if not d.exists(): return jsonify({"ok": False, "error": "报告尚未生成"}), 404
    buf = BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for f in d.rglob("*"):
            if f.is_file(): zf.write(str(f), str(f.relative_to(d)))
    buf.seek(0)
    return send_file(buf, mimetype="application/zip", as_attachment=True, download_name="allure-report.zip")


@app.route("/api/scripts/download-all", methods=["GET"])
def api_scripts_download_all():
    buf = BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for name in ("conftest.py", "test_api.py", "yaml_runner.py"):
            src = BASE_DIR / "tests" / name
            if src.exists(): zf.write(str(src), name)
    buf.seek(0)
    return send_file(buf, mimetype="application/zip", as_attachment=True, download_name="pytest_scripts.zip")


@app.route("/api/config", methods=["GET"])
def api_config():
    ok = bool(_CFG_DEEPSEEK_KEY)
    allure_ok = _find_allure() != "allure" or shutil.which("allure") is not None
    return jsonify({"deepseek_configured": ok,
                    "deepseek_key_masked": _CFG_DEEPSEEK_KEY[:8] + "***" if ok else "",
                    "allure_available": allure_ok})


@app.route("/")
def index():
    return render_template("index.html")


if __name__ == "__main__":
    os.chdir(BASE_DIR)
    app.run(host="0.0.0.0", port=5000, debug=True, threaded=True)
