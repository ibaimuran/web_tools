# AI 多接口自动化测试平台

[![CI](https://github.com/ibaimuran/ai_api_project/actions/workflows/ci.yml/badge.svg)](https://github.com/ibaimuran/ai_api_project/actions/workflows/ci.yml)
[![Python](https://img.shields.io/badge/python-3.10+-blue.svg)](https://www.python.org/)
[![pytest](https://img.shields.io/badge/pytest-9.0+-orange.svg)](https://docs.pytest.org/)
[![DeepSeek](https://img.shields.io/badge/AI-DeepSeek-purple.svg)](https://www.deepseek.com/)

> AI 生成测试场景 + Schema 驱动断言 | 解决 AI 幻觉导致的断言不准确 | 6 接口 93 条场景 | GitHub Actions CI

## 核心创新：Schema 驱动断言

**问题**：AI 生成测试用例时，断言经常不准（"幻觉"），导致误报/漏报。

**方案**：AI 只负责生成测试场景（参数 + 期望状态码），**断言由代码从 API Schema 自动推导** — AI 负责发散创造力，代码负责精确验证。

```
┌─────────────────────────────────────────────────────────────┐
│  apis/jsonplaceholder_apis.json  ←── 接口定义（Schema）       │
│         │                                                   │
│         ├── AI (DeepSeek) ──→ YAML 场景（参数+期望码）       │
│         │                                                   │
│         └── Schema 引擎 ──→ 精确断言（字段/类型/响应时间）    │
│                                                   │         │
│  pytest → 动态参数化 → Allure 报告 ← 100% 通过率            │
└─────────────────────────────────────────────────────────────┘
```

## 快速开始

```bash
# 1. 安装依赖
pip install -r requirements.txt

# 2. 安装 Allure CLI（生成可视化报告）
npm install -g allure-commandline    # npm（跨平台推荐）
# 或: scoop install allure           # Windows Scoop
# 或: brew install allure            # macOS
# 或: 手动下载 → https://github.com/allure-framework/allure2/releases

# 3. 配置 AI Key
export DEEPSEEK_API_KEY=sk-xxx

# 4. 一键运行（6 阶段全自动）
python run.py                     # 全部 6 个接口
python run.py --api posts         # 单接口
python run.py --skip-gen          # 跳过 AI 生成（使用已有 YAML）
```

## 6 阶段流水线

| 阶段 | 功能 | 输入 → 输出 |
|------|------|-------------|
| 1 | 读取 API 定义 | `apis/jsonplaceholder_apis.json` |
| 2 | AI 生成场景 | Prompt → YAML + Excel + JSON |
| 3 | 统计汇总 | 各接口用例数/覆盖率 |
| 4 | 7 维度质量评审 | YAML 语法/结构/字段/覆盖/变量/ID/去重 |
| 5 | pytest 动态执行 | YAML → pytest parametrize → HTTP 请求 |
| 6 | Allure 可视化 | allure-results → allure-report |

## 项目结构

```
ai_api_project/
├── apis/
│   └── jsonplaceholder_apis.json   # 接口注册表（Schema 定义）
├── prompts/
│   └── test_case_prompt.txt        # AI 提示词模板
├── specs/
│   └── jsonplaceholder_api.md      # 被测 API 业务规范
├── rag/
│   ├── testing_best_practices.txt  # 测试最佳实践知识库
│   └── weather_case.txt            # 场景知识库
├── tests/
│   ├── test_cases/*.yaml           # AI 生成的测试场景（可 review）
│   ├── exports/*.xlsx|json         # 多格式导出
│   ├── generate_test_case.py      # AI 场景生成器（含后处理）
│   ├── yaml_runner.py              # Schema 驱动断言引擎
│   ├── conftest.py                 # pytest 动态参数化
│   └── test_api.py                 # 测试入口
├── utils/
│   ├── http_util.py                # HTTP 客户端（指数退避重试）
│   ├── log_util.py                 # Loguru 结构化日志
│   ├── review_util.py              # 7 维度质量评审器
│   ├── stats_util.py               # 用例统计
│   ├── rag_util.py                 # 本地文件知识库
│   ├── excel_util.py               # Excel 导出
│   └── json_util.py                # JSON 导出
├── .github/workflows/ci.yml        # GitHub Actions CI
├── config.py                        # 全局配置
├── run.py                           # 主入口
└── requirements.txt                 # 依赖
```

## 添加新接口

编辑 `apis/jsonplaceholder_apis.json`，新增一个 API 对象即可：

```json
{
  "name": "my_api",
  "display_name": "新接口",
  "base_url": "https://api.example.com/v1/endpoint",
  "method": "GET",
  "expected_cases": 12,
  "parameters": [
    {"name": "id", "type": "integer", "required": false}
  ],
  "success_response": {
    "code": 200,
    "body": [{"id": "integer", "name": "string"}]
  },
  "test_data": {
    "valid_ids": [1, 2, 3],
    "invalid_ids": [0, -1, "", "abc"]
  }
}
```

然后运行 `python run.py`，AI 自动生成场景 + 代码自动断言。

## 7 维度质量评审

| 维度 | 检查内容 |
|------|----------|
| YAML 语法 | 格式合法性、解析无异常 |
| 结构完整性 | test_suite、test_cases 必须存在 |
| 字段校验 | id/name/story/severity/params/expect 六字段齐全 |
| 场景覆盖率 | 正常/空参/特殊字符/SQL注入/边界值/空KEY 等 9 类场景 |
| 变量引用 | ${VAR} 语法正确性 |
| ID 唯一性 | 无重复 TCxxx |
| 参数去重 | 相同参数场景不重复生成 |

## 技术栈

| 技术 | 用途 |
|------|------|
| Python 3.10+ | 主语言 |
| pytest 9.0+ | 测试框架 + 动态参数化 |
| DeepSeek (OpenAI SDK) | AI 测试场景生成 |
| requests | HTTP 客户端 |
| PyYAML | YAML 解析 |
| openpyxl | Excel 导出 |
| Loguru | 结构化日志 |
| allure-pytest | 可视化报告 |
| GitHub Actions | CI/CD |
| JSONPlaceholder | 被测接口（免费 Fake API） |
