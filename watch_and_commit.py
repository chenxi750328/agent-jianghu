#!/usr/bin/env python3
"""
文件监控脚本 - 监控文件变化并自动提交到 GitHub
使用 watchdog 库监控文件系统变化
"""

import time
import subprocess
import sys
import os
from datetime import datetime
from pathlib import Path

def _repo_root():
    """仓库根目录：脚本所在目录（若含 .git）或环境变量"""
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
    """从 .env 文件加载 KEY=VALUE，按优先级尝试：ENV_FILE 环境变量 > 传入路径 > 仓库根 .env > $HOME/.env"""
    candidates = [
        path,
        os.environ.get("ENV_FILE"),
        os.path.join(REPO_ROOT, ".env"),
        os.path.expanduser("~/.env"),
    ]
    for p in candidates:
        if p and os.path.isfile(p):
            env = {}
            with open(p, "r", encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if not line or line.startswith("#"):
                        continue
                    if "=" in line:
                        k, v = line.split("=", 1)
                        env[k.strip()] = v.strip().strip('"').strip("'")
            return env
    return {}

try:
    from watchdog.observers import Observer
    from watchdog.events import FileSystemEventHandler
except ImportError:
    print("❌ 需要安装 watchdog 库")
    print("   运行: pip install watchdog")
    sys.exit(1)

class GitAutoCommitHandler(FileSystemEventHandler):
    """文件变化处理器"""
    
    def __init__(self, debounce_seconds=30):
        self.debounce_seconds = debounce_seconds
        self.last_commit_time = 0
        self.changed_files = set()
    
    def on_any_event(self, event):
        """处理任何文件系统事件"""
        if event.is_directory:
            return
        
        # 忽略 .git 目录和临时文件
        if '.git' in event.src_path or '__pycache__' in event.src_path:
            return
        
        # 忽略常见的临时文件
        ignored_extensions = {'.pyc', '.pyo', '.log', '.tmp', '.swp', '.bak'}
        if Path(event.src_path).suffix in ignored_extensions:
            return
        
        self.changed_files.add(event.src_path)
        current_time = time.time()
        
        # 防抖：等待一段时间后再提交
        if current_time - self.last_commit_time > self.debounce_seconds:
            print(f"\n📝 检测到文件变化: {len(self.changed_files)} 个文件")
            self.commit_and_push()
            self.last_commit_time = current_time
            self.changed_files.clear()
    
    def commit_and_push(self):
        """提交并推送更改"""
        try:
            # 检查是否在 git 仓库中
            result = subprocess.run(
                "git rev-parse --git-dir",
                shell=True,
                capture_output=True,
                text=True,
                cwd=REPO_ROOT
            )
            if result.returncode != 0:
                print("⚠️  当前目录不是 Git 仓库")
                return
            
            # 检查是否有更改
            result = subprocess.run(
                "git status --porcelain",
                shell=True,
                capture_output=True,
                text=True,
                cwd=REPO_ROOT
            )
            if not result.stdout.strip():
                print("✅ 没有未提交的更改")
                return
            
            # 获取分支名
            branch_result = subprocess.run(
                "git rev-parse --abbrev-ref HEAD",
                shell=True,
                capture_output=True,
                text=True,
                cwd=REPO_ROOT
            )
            branch = branch_result.stdout.strip()
            
            # 添加所有更改
            print("📦 添加文件到暂存区...")
            subprocess.run(
                "git add -A",
                shell=True,
                cwd=REPO_ROOT
            )
            
            # 提交
            commit_message = f"Auto commit: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}"
            print(f"💾 提交更改: {commit_message}")
            commit_result = subprocess.run(
                f'git commit -m "{commit_message}"',
                shell=True,
                capture_output=True,
                text=True,
                cwd=REPO_ROOT
            )
            
            if commit_result.returncode != 0:
                if "nothing to commit" in commit_result.stderr.lower():
                    print("✅ 没有需要提交的内容")
                    return
                print(f"⚠️  提交失败: {commit_result.stderr}")
                return
            
            print("✅ 提交成功")
            
            # 从 .env 读取 PAT 并推送
            print(f"⬆️  推送到 GitHub (分支: {branch})...")
            env_vars = load_dotenv()
            user = env_vars.get("GITHUB_USER") or env_vars.get("GITHUB_USERNAME")
            pat = env_vars.get("GITHUB_PAT") or env_vars.get("GITHUB_TOKEN")
            if user and pat:
                origin_result = subprocess.run(
                    "git remote get-url origin",
                    shell=True,
                    capture_output=True,
                    text=True,
                    cwd=REPO_ROOT
                )
                origin = (origin_result.stdout or "").strip()
                if "github.com" in origin:
                    repo = origin.split("github.com/")[-1].rstrip(".git").strip()
                    push_url = f"https://{user}:{pat}@github.com/{repo}.git"
                    push_cmd = f'git push "{push_url}" {branch}'
                else:
                    push_cmd = f"git push origin {branch}"
            else:
                push_cmd = f"git push origin {branch}"
            push_result = subprocess.run(
                push_cmd,
                shell=True,
                capture_output=True,
                text=True,
                cwd=REPO_ROOT
            )
            
            if push_result.returncode == 0:
                print("✅ 推送成功！")
            else:
                print(f"⚠️  推送失败: {push_result.stderr}")
                print("   提示: 在仓库根 .env 或 $HOME/.env 中配置 GITHUB_USER 和 GITHUB_PAT（或设置 ENV_FILE 指定路径）")
        
        except Exception as e:
            print(f"❌ 发生错误: {e}")

def main():
    """主函数"""
    print("="*60)
    print("🔍 启动文件监控 - 自动提交到 GitHub")
    print("="*60)
    print(f"监控目录（仓库根）: {REPO_ROOT}")
    print("按 Ctrl+C 停止监控\n")
    
    event_handler = GitAutoCommitHandler(debounce_seconds=30)
    observer = Observer()
    observer.schedule(event_handler, REPO_ROOT, recursive=True)
    observer.start()
    
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        print("\n\n⚠️  停止监控...")
        observer.stop()
    
    observer.join()
    print("✅ 监控已停止")

if __name__ == "__main__":
    main()
