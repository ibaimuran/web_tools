# AI 多接口自动化测试平台

基于 **Schema 驱动断言** 的多接口自动化测试框架。AI（DeepSeek）负责生成测试场景，确定性代码根据 `apis/jsonplaceholder_apis.json` 中的 API Schema 自动生成精确断言，解决 AI 幻觉问题。

## 核心亮点

- **Schema 驱动断言**：AI 只生成场景参数，断言由代码从 API 定义自动推导，100% 通过率
- **多接口注册表**：`apis/jsonplaceholder_apis.json` 统一管理，新增接口只需添加 JSON 配置
- **7 维度质量评审**：YAML 语法、结构、字段、覆盖率、变量、ID 唯一性、参数去重
- **动态参数化**：pytest 从 YAML 文件自动发现并参数化所有测试场景
- **多格式导出**：YAML → Excel → JSON → Allure 全链路
- **零依赖运行**：被测接口为 JSONPlaceholder（免费 Fake API），无需 API Key

## 快速开始

```bash
# 1. 安装依赖
pip install -r requirements.txt

# 2. 配置 AI Key
set DEEPSEEK_API_KEY=sk-xxx       # Windows
# export DEEPSEEK_API_KEY=sk-xxx  # Linux/Mac

# 3. 一键运行（6阶段全自动）
python run.py                     # 全流程（6个接口）
python run.py --api posts         # 单接口
python run.py --skip-gen          # 跳过AI生成（使用已有YAML）
```

## 6 阶段流水线

| 阶段 | 功能 | 实现 |
|------|------|------|
| 1 | 读取 API 定义 | `apis/jsonplaceholder_apis.json` |
| 2 | AI 生成 YAML + Excel + JSON | `tests/generate_test_case.py` |
| 3 | 统计汇总 | `utils/stats_util.py` |
| 4 | 7 维度质量评审 | `utils/review_util.py` |
| 5 | pytest 动态参数化执行 | `tests/conftest.py` + `test_api.py` |
| 6 | Allure 可视化报告 | `allure-pytest` |

## 项目结构

```
ai_api_project/
├── apis/jsonplaceholder_apis.json              # 接口注册表（6个JSONPlaceholder端点）
├── prompts/test_case_prompt.txt # AI 提示词模板
├── rag/                         # RAG 知识库
├── specs/                       # API 业务规范文档
├── tests/
│   ├── test_cases/*.yaml       # AI 生成的测试场景
│   ├── exports/*.xlsx|json     # 导出文件
│   ├── generate_test_case.py   # AI 场景生成器
│   ├── yaml_runner.py          # Schema 驱动断言引擎
│   ├── conftest.py             # pytest 动态参数化
│   └── test_api.py             # 测试入口
├── utils/
│   ├── log_util.py             # Loguru 日志（每次运行独立文件）
│   ├── http_util.py            # HTTP 客户端（指数退避重试）
│   ├── review_util.py          # 7 维度评审
│   ├── stats_util.py           # 用例统计
│   ├── rag_util.py             # 本地文件知识库
│   ├── excel_util.py           # Excel 导出
│   └── json_util.py            # JSON 导出
├── docs/                        # 项目文档
├── config.py                    # 全局配置
├── run.py                       # 主入口
└── requirements.txt             # 依赖
```

## 添加新接口

编辑 `apis/jsonplaceholder_apis.json`，新增一个 API 对象：

```json
{
  "name": "my_api",
  "display_name": "新接口",
  "base_url": "https://api.example.com/v1/endpoint",
  "method": "GET",
  "expected_cases": 12,
  "description": "接口描述",
  "parameters": [
    {"name": "id", "type": "integer", "required": false, "desc": "查询ID"}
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

运行 `python run.py` 即可自动生成并测试新接口。如果接口需要认证，添加 `"api_key_var": "MY_KEY"` 字段。

## 技术栈

| 技术 | 用途 |
|------|------|
| Python 3.10+ | 主语言 |
| pytest 8.0+ | 测试框架 |
| Loguru | 结构化日志 |
| PyYAML | YAML 解析 |
| openpyxl | Excel 导出 |
| requests | HTTP 客户端 |
| allure-pytest | 测试报告 |
| openai SDK | AI 调用（兼容 DeepSeek） |
| JSONPlaceholder | 被测接口（免费 Fake API） |

## 文档

- [设计思路与架构](docs/02-设计思路与架构.md)
- [问题与解决方案](docs/03-问题与解决方案.md)
- [面试高频问题](docs/04-面试高频问题.md)
- [知识点汇总](docs/06-知识点汇总.md)
