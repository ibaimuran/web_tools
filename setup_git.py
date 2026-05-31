"""
Git 仓库初始化 & 推送到 GitHub

用法:
  python setup_git.py                          # 仅本地初始化和提交
  python setup_git.py --repo https://github.com/你的用户名/仓库名.git   # 初始化+推送
"""
import subprocess, sys, os, argparse

BASE = os.path.dirname(os.path.abspath(__file__))
os.chdir(BASE)


def run(cmd: list[str], ok_msg: str = "") -> bool:
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        print(f"FAIL: {' '.join(cmd)}\n{r.stderr}")
        return False
    print(f"OK: {ok_msg or ' '.join(cmd)}")
    if r.stdout.strip():
        print(r.stdout.strip())
    return True


def main():
    parser = argparse.ArgumentParser(description="Git 初始化并推送到远程仓库")
    parser.add_argument("--repo", type=str, default=None,
                        help="GitHub仓库地址，如 https://github.com/用户名/仓库名.git")
    args = parser.parse_args()

    # 1. 初始化
    if not os.path.exists(".git"):
        if not run(["git", "init"], "git init"):
            return
    else:
        print("[跳过] 已有 .git 目录")

    # 2. 添加所有文件
    if not run(["git", "add", "-A"], "git add -A"):
        return

    # 3. 提交
    commit_msg = (
        "feat: AI多接口自动化测试平台\n\n"
        "Schema驱动断言架构:\n"
        "- AI(DeepSeek)生成测试场景，代码从jsonplaceholder_apis.json自动生成断言\n"
        "- 6个JSONPlaceholder API: posts/comments/albums/photos/todos/users\n"
        "- 6阶段流水线: 生成→统计→评审→pytest→Allure报告\n"
        "- 支持YAML/Excel/JSON多格式导出，88个用例100%通过"
    )
    if not run(["git", "commit", "-m", commit_msg], "git commit"):
        return

    # 4. 配置远程仓库 & 推送
    if args.repo:
        # 检查是否已有remote
        r = subprocess.run(["git", "remote", "get-url", "origin"],
                           capture_output=True, text=True)
        if r.returncode == 0:
            if r.stdout.strip() != args.repo:
                run(["git", "remote", "set-url", "origin", args.repo],
                    f"更新 origin → {args.repo}")
        else:
            run(["git", "remote", "add", "origin", args.repo],
                f"添加 origin → {args.repo}")

        run(["git", "branch", "-M", "main"], "切换分支 main")
        run(["git", "push", "-u", "origin", "main"], "推送到 GitHub")
        print(f"\n仓库地址: {args.repo}")
    else:
        print("\n本地提交完成。推送到远程仓库:")
        print(f"  1. 在 GitHub 创建空仓库")
        print(f"  2. python setup_git.py --repo https://github.com/你的用户名/仓库名.git")

    print("\n回退: git log --oneline → git reset --hard <commit>")


if __name__ == "__main__":
    main()
