---
name: run-all
description: 6阶段全自动测试流水线（AI生成→统计→评审→pytest→Allure）
---

# 一键执行

```bash
python run.py                 # 全流程（6个JSONPlaceholder接口）
python run.py --api posts     # 单接口
python run.py --skip-gen      # 跳过AI生成（使用已有YAML）
```

6阶段: 读取 jsonplaceholder_apis.json → AI(DeepSeek) 生成 YAML+Excel+JSON → 统计 → 7维度评审 → pytest 动态参数化 → Allure 报告

# 单独评审

```bash
python -c "
from utils.review_util import test_reviewer
from pathlib import Path
for n in ['posts','comments','albums','photos','todos','users']:
    p = Path(f'tests/test_cases/{n}.yaml')
    if p.exists():
        test_reviewer.review(p.read_text('utf-8'), n)
"
```

# 单独运行测试

```bash
pytest tests/test_api.py -v --tb=short           # 运行所有YAML场景
pytest tests/test_api.py -v -k "posts"            # 只跑posts接口
pytest tests/test_api.py -v --alluredir=allure-results --clean-alluredir
```

# Git 操作

```bash
git log --oneline -5              # 查看历史
git reset --hard <commit>         # 回退到指定版本
git reset --hard HEAD~1           # 回退到上一版本
git stash && git stash pop        # 暂存/恢复
```
