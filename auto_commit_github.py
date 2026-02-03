#!/usr/bin/env python3
"""
自动提交和推送到 GitHub 的脚本
可以设置为定时任务或文件监控脚本
从 .env 读取 GITHUB_USER、GITHUB_PAT 进行推送（会依次尝试：ENV_FILE、仓库根 .env、$HOME/.env）
"""

import subprocess
import sys
import os
from datetime import datetime
from pathlib import Path

# 仓库根目录：脚本所在目录，或环境变量 REPO_ROOT / HOME
def _repo_root():
    script_dir = os.path.dirname(os.path.abspath(__file__))
    if os.path.isdir(os.path.join(script_dir, ".git")):
        return script_dir
    for env_key in ("REPO_ROOT", "WORKSPACE", "HOME"):
        root = os.environ.get(env_key)
        if root and os.path.isdir(os.path.join(os.path.expanduser(root), ".git")):
            return os.path.expanduser(root)
    return os.path.expanduser("~")

REPO_ROOT = _repo_root()

def load_dotenv(path=None):
    """从 .env 文件加载 KEY=VALUE，返回 dict。优先：ENV_FILE > 传入路径 > 仓库根 > agentfuture/.env > $HOME/.env"""
    for candidate in [
        path,
        os.environ.get("ENV_FILE"),
        os.path.join(REPO_ROOT, ".env"),
        os.path.join(REPO_ROOT, "agentfuture", ".env"),
        os.path.expanduser("~/.env"),
    ]:
        if candidate and os.path.isfile(candidate):
            path = candidate
            break
    else:
        return {}
    env = {}
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            if "=" in line:
                k, v = line.split("=", 1)
                env[k.strip()] = v.strip().strip('"').strip("'")
    return env

def run_command(cmd, check=True, env=None):
    """执行 shell 命令（在仓库根目录执行）"""
    try:
        result = subprocess.run(
            cmd,
            shell=True,
            capture_output=True,
            text=True,
            check=check,
            cwd=REPO_ROOT,
            env=env or os.environ.copy(),
        )
        return result.stdout.strip(), result.stderr.strip(), result.returncode
    except subprocess.CalledProcessError as e:
        return e.stdout.strip(), e.stderr.strip(), e.returncode

def check_git_status():
    """检查是否有未提交的更改"""
    stdout, stderr, code = run_command("git status --porcelain", check=False)
    return stdout != "" and code == 0

def auto_commit_and_push():
    """自动提交并推送到 GitHub"""
    print(f"\n{'='*60}")
    print(f"🔄 自动提交检查 - {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"{'='*60}\n")
    
    # 检查是否在 git 仓库中
    stdout, stderr, code = run_command("git rev-parse --git-dir", check=False)
    if code != 0:
        print("❌ 当前目录不是 Git 仓库")
        return False
    
    # 检查是否有更改
    if not check_git_status():
        print("✅ 没有未提交的更改")
        return True
    
    # 获取当前分支
    branch, _, _ = run_command("git rev-parse --abbrev-ref HEAD", check=False)
    if not branch:
        print("⚠️  无法获取当前分支")
        return False
    
    print(f"📝 检测到未提交的更改 (分支: {branch})")
    
    # 添加所有更改
    print("📦 添加文件到暂存区...")
    stdout, stderr, code = run_command("git add -A", check=False)
    if code != 0:
        print(f"❌ 添加文件失败: {stderr}")
        return False
    
    # 提交更改
    commit_message = f"Auto commit: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}"
    print(f"💾 提交更改: {commit_message}")
    stdout, stderr, code = run_command(
        f'git commit -m "{commit_message}"',
        check=False
    )
    if code != 0:
        if "nothing to commit" in stderr.lower():
            print("✅ 没有需要提交的内容")
            return True
        print(f"⚠️  提交失败: {stderr}")
        return False
    
    print("✅ 提交成功")
    
    # 从 .env 读取 PAT 并推送到远程
    print(f"⬆️  推送到 GitHub (分支: {branch})...")
    env_vars = load_dotenv()
    user = env_vars.get("GITHUB_USER") or env_vars.get("GITHUB_USERNAME")
    pat = env_vars.get("GITHUB_PAT") or env_vars.get("GITHUB_TOKEN")
    if user and pat:
        # 使用带凭证的 URL 推送，不写入 git config
        stdout, _, _ = run_command("git remote get-url origin", check=False)
        origin = (stdout or "").strip()
        if "github.com" in origin and ("@" not in origin or "http" in origin):
            # 解析 repo: https://github.com/user/repo.git -> user/repo
            if "github.com/" in origin:
                repo = origin.split("github.com/")[-1].rstrip(".git").strip()
            else:
                repo = f"{user}/agent-jianghu"
            push_url = f"https://{user}:{pat}@github.com/{repo}.git"
            stdout, stderr, code = run_command(
                f'git push "{push_url}" {branch}', check=False
            )
        else:
            stdout, stderr, code = run_command(
                f"git push origin {branch}", check=False
            )
    else:
        stdout, stderr, code = run_command(
            f"git push origin {branch}", check=False
        )
    if code == 0:
        print("✅ 推送成功！")
        return True
    else:
        print(f"⚠️  推送失败: {stderr}")
        print("   提示: 在仓库根 .env 或 $HOME/.env 中配置 GITHUB_USER/GITHUB_PAT（或设置 ENV_FILE 指定路径）")
        return False

def push_only():
    """仅推送当前分支，不提交"""
    branch, _, _ = run_command("git rev-parse --abbrev-ref HEAD", check=False)
    if not branch:
        print("❌ 无法获取当前分支")
        return False
    env_vars = load_dotenv()
    user = env_vars.get("GITHUB_USER") or env_vars.get("GITHUB_USERNAME")
    pat = env_vars.get("GITHUB_PAT") or env_vars.get("GITHUB_TOKEN")
    if not user or not pat:
        print("❌ 未找到凭证。在仓库根 .env 或 $HOME/.env 中配置 GITHUB_USER/GITHUB_PAT（或设置 ENV_FILE）")
        return False
    stdout, _, _ = run_command("git remote get-url origin", check=False)
    origin = (stdout or "").strip()
    repo = origin.split("github.com/")[-1].rstrip(".git").strip() if "github.com/" in origin else f"{user}/agent-jianghu"
    push_url = f"https://{user}:{pat}@github.com/{repo}.git"
    print(f"🔄 推送 {branch} 到 GitHub...")
    _, stderr, code = run_command(f'git push "{push_url}" {branch}', check=False)
    if code == 0:
        print("✅ 推送成功")
        return True
    print(f"⚠️  推送失败: {stderr}")
    return False

if __name__ == "__main__":
    push_only_mode = "--push-only" in sys.argv or "-p" in sys.argv
    try:
        success = push_only() if push_only_mode else auto_commit_and_push()
        sys.exit(0 if success else 1)
    except KeyboardInterrupt:
        print("\n\n⚠️  操作被用户中断")
        sys.exit(1)
    except Exception as e:
        print(f"\n❌ 发生错误: {e}")
        sys.exit(1)
