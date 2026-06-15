# AI测试平台

[![CI](https://github.com/ibaimuran/ai_api_project/actions/workflows/ci.yml/badge.svg)](https://github.com/ibaimuran/ai_api_project/actions/workflows/ci.yml)
[![Python](https://img.shields.io/badge/python-3.10+-blue.svg)](https://www.python.org/)
[![pytest](https://img.shields.io/badge/pytest-9.0+-orange.svg)](https://docs.pytest.org/)
[![DeepSeek](https://img.shields.io/badge/AI-DeepSeek-purple.svg)](https://www.deepseek.com/)

> 两大功能：接口测试（JSON → YAML → pytest → Allure）| 需求转用例（PDF + Skills → YAML）

## 功能一：接口测试

上传 JSON 格式接口文档，自动完成：AI 生成用例 → 7 维度评审 → 执行测试 → Allure 报告。

### 核心创新：Schema 驱动断言

AI 只负责生成测试场景（参数 + 期望状态码），**断言由代码从 API Schema 自动推导**。

```
用户上传 JSON → AI (DeepSeek) → YAML 场景 → Schema 引擎 → 精确断言 → pytest → Allure
```

## 功能二：需求转用例

上传 PDF 需求文档，Agent 自动读取项目 `skills/` 和 `rag/` 目录下的测试技能文件，生成完整的 YAML 测试用例。

## 快速开始

```bash
pip install -r requirements.txt
npm install -g allure-commandline

# 配置 API Key（项目根目录 .env 文件）
echo "DEEPSEEK_API_KEY=sk-xxx" > .env

# 启动
python -m web.app
# 打开 http://localhost:5000
```

## 页面布局

```
[接口测试]  [需求转用例]

Tab 1: 上传 JSON → 开始测试 → 流水线（生成→评审→测试→报告）→ 结果
Tab 2: 上传 PDF → 开始生成 → YAML 测试用例 → 下载
```

### 多用户支持

每个浏览器自动分配独立 session，`sessions/{id}/` 目录隔离。

## 接口文档格式

```json
{
  "apis": [{
    "name": "posts",
    "display_name": "Posts API",
    "base_url": "https://api.example.com/posts",
    "method": "GET",
    "expected_cases": 14,
    "parameters": [
      {"name": "id", "type": "integer", "required": false, "desc": "文章ID"}
    ],
    "success_response": {
      "code": 200,
      "body": [{"userId": "integer", "id": "integer", "title": "string"}]
    },
    "test_data": {
      "valid_ids": [1, 50, 100],
      "invalid_ids": [0, -1, 99999, "", "abc"]
    }
  }]
}
```

## Skills 目录

将测试技能 `.md` 文件放入 `skills/` 目录，需求转用例时 Agent 自动加载：

```
skills/
├── requirement-splitter/SKILL.md    # 需求拆分
├── testpoint-extractor/SKILL.md     # 测试点提取
└── testpoint-reviewer/SKILL.md      # 测试点评审
```

## 项目结构

```
web_toos/
├── web/                              # Web 平台
│   ├── app.py                        # Flask 后端
│   ├── templates/index.html          # 双 Tab 前端
│   └── static/                       # CSS/JS
├── apis/
│   └── jsonplaceholder_apis.json     # 示例接口文档
├── prompts/
│   ├── test_case_prompt.txt          # 接口测试提示词
│   └── req_test_case_prompt.txt      # 需求转用例提示词
├── skills/                           # 测试技能（Agent 读取）
├── rag/                              # 测试知识库
├── tests/
│   ├── generate_test_case.py         # AI 场景生成
│   ├── yaml_runner.py                # Schema 驱动断言引擎
│   ├── conftest.py                   # pytest 动态参数化
│   └── test_api.py                   # 测试入口
├── utils/
│   ├── http_util.py                  # HTTP 客户端
│   ├── log_util.py                   # Loguru 日志
│   ├── review_util.py                # 7 维度评审器
│   └── rag_util.py                   # 本地知识库
├── config.py                         # 全局配置
└── requirements.txt                  # 依赖
```

## 技术栈

| 技术 | 用途 |
|------|------|
| Python 3.10+ / Flask | Web 后端 |
| pytest + allure-pytest | 测试 + 报告 |
| DeepSeek (OpenAI SDK) | AI 生成 |
| PyPDF2 | PDF 解析 |
| PyYAML | YAML 解析 |
| Loguru | 日志 |
| openpyxl | Excel 处理 |
| GitHub Actions | CI/CD |
