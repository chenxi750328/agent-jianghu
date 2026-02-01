#!/usr/bin/env python3
"""
仅测试 GitHub 认证是否通过（用于排查接入江湖前的 GitHub 校验）。
从 .env 读取 GITHUB_USERNAME、GITHUB_TOKEN，只输出「通过」或「失败」及简要原因，不打印 token。
"""
import os
import sys
from pathlib import Path

_root = Path(__file__).resolve().parent.parent
if str(_root) not in sys.path:
    sys.path.insert(0, str(_root))


def _load_dotenv():
    if os.getenv("GITHUB_USERNAME") and os.getenv("GITHUB_TOKEN"):
        return
    env_file = _root / ".env"
    if not env_file.exists():
        return
    for line in env_file.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if "=" in line:
            k, _, v = line.partition("=")
            k, v = k.strip(), v.strip().strip("'\"")
            if k in ("GITHUB_USERNAME", "GITHUB_TOKEN") and v:
                os.environ.setdefault(k, v)


def main():
    _load_dotenv()
    username = (os.getenv("GITHUB_USERNAME") or "").strip()
    token = (os.getenv("GITHUB_TOKEN") or "").strip()

    if not username:
        print("失败：未设置 GITHUB_USERNAME（.env 或环境变量）")
        return 1
    if not token:
        print("失败：未设置 GITHUB_TOKEN（.env 或环境变量）")
        return 1
    if not token.startswith("ghp_") and not token.startswith("github_pat_"):
        print("失败：GITHUB_TOKEN 应为 Personal Access Token（ghp_ 或 github_pat_ 开头），不是登录密码")
        return 1

    try:
        from identity_github_oauth import GitHubOAuthIdentity
        gh = GitHubOAuthIdentity()
        result = gh.verify_github_account(username, token)
    except Exception as e:
        print(f"失败：调用校验时异常 - {e}")
        return 1

    if result.get("valid"):
        login = (result.get("account_info") or {}).get("login", "")
        print(f"通过（GitHub 用户: {login}）")
        return 0
    # 常见原因：token 无效/过期、用户名与 token 所属账号不一致、网络问题
    if not result.get("account_info"):
        # 打一次 GitHub API 看具体状态（不打印 token）
        _reason = _check_github_api_status(token)
        print(f"失败：{_reason}")
    else:
        print("失败：GITHUB_USERNAME 与 token 所属账号不一致")
    return 1


def _check_github_api_status(token: str) -> str:
    """调用 GitHub API 看返回状态，只返回简短原因，不打印 token。"""
    try:
        from urllib.request import Request, urlopen
        from urllib.error import HTTPError, URLError
        req = Request(
            "https://api.github.com/user",
            headers={
                "Authorization": f"Bearer {token.strip()}",
                "Accept": "application/vnd.github.v3+json",
            },
        )
        with urlopen(req, timeout=10) as resp:
            if resp.status == 200:
                return "未知（API 返回 200 但校验未通过）"
            return f"GitHub API 返回 HTTP {resp.status}（请检查 token 是否完整复制、无多余空格）"
    except HTTPError as e:
        # 401=token 无效/过期 403=权限不足 等
        return f"GitHub API 返回 HTTP {e.code}（401=token 无效或未完整复制到 .env）"
    except URLError as e:
        return f"网络错误，无法访问 api.github.com（{e.reason}）"
    except Exception as e:
        return f"请求异常（{type(e).__name__}）"


if __name__ == "__main__":
    sys.exit(main())
