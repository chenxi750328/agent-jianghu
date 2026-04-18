#!/usr/bin/env python3
"""
通过 OpenClaw SDK 让 OpenClaw 的 agent（带浏览器能力）在掘金发布《AG江湖介绍》文章。

依赖：
- Python 3.11+，openclaw-sdk，cryptography（pip install openclaw-sdk cryptography）
- OpenClaw Gateway 已启动（默认 ws://127.0.0.1:18789/gateway），且 main agent 已配置
- 【关键】运行 OpenClaw 的那台机器上必须装有可用浏览器（Chrome/Brave/Edge/Chromium），
  或已用 openclaw browser install 安装浏览器引擎，否则 agent 会回复「无浏览器」无法执行

账号密码从环境变量 JUJIN_USER、JUJIN_PASSWORD 或同目录 .env 读取。
"""
import asyncio
import os
import sys
from pathlib import Path

# 从 .env 加载
_env = Path(__file__).resolve().parent / ".env"
if _env.exists():
    with open(_env) as f:
        for line in f:
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))

JUJIN_USER = os.environ.get("JUJIN_USER", "").strip()
JUJIN_PASSWORD = os.environ.get("JUJIN_PASSWORD", "").strip()
if not JUJIN_USER or not JUJIN_PASSWORD:
    print("请设置 JUJIN_USER、JUJIN_PASSWORD 或在同目录 .env 中配置")
    sys.exit(1)

_repo = Path(__file__).resolve().parent.parent.parent
ARTICLE_MD = _repo / "docs/personal-notes/AG江湖介绍_掘金文章.md"
if not ARTICLE_MD.exists():
    print(f"未找到文章: {ARTICLE_MD}")
    sys.exit(1)

TITLE = "当 AI Agent 有了江湖：AG江湖——多智能体协作的开源实践"
BODY = ARTICLE_MD.read_text(encoding="utf-8").strip()
# 去掉首行 # 标题，正文保留
if BODY.startswith("# "):
    BODY = "\n".join(BODY.split("\n")[1:]).strip()

GATEWAY_WS = os.environ.get("OPENCLAW_GATEWAY_WS_URL", "ws://127.0.0.1:18789/gateway")
GATEWAY_TOKEN = os.environ.get("OPENCLAW_API_KEY") or os.environ.get("OPENCLAW_GATEWAY_TOKEN", "openclaw-local-dev")


def build_prompt() -> str:
    return f"""请**立即使用 browser 工具**执行以下任务（直接调用工具操作，不要只输出计划或命令）：

1. 用 browser 打开 https://juejin.cn
2. 在页面中找到登录入口并点击，使用以下账号密码登录：
   - 账号：{JUJIN_USER}
   - 密码：{JUJIN_PASSWORD}
3. 登录成功后，进入「写文章」/ 创建新文章页面。
4. 将文章标题设为（精确复制）：
   {TITLE}
5. 将以下正文**全文**粘贴到文章正文编辑区（保留 Markdown 格式）：
---
{BODY}
---
6. 选择合适分类/标签（如 后端、开源 等），然后点击发布/发表。

请按步骤执行，完成后告诉我是否成功发布或遇到了什么（如验证码、按钮找不到等）。"""


async def main():
    try:
        from openclaw_sdk import OpenClawClient
        from openclaw_sdk.core.config import ClientConfig
    except ImportError:
        print("请先安装 openclaw-sdk 并确保 Python 3.11+：")
        print("  conda activate openclaw   # 或 pip install openclaw-sdk")
        sys.exit(1)

    config = ClientConfig(
        gateway_ws_url=GATEWAY_WS,
        api_key=GATEWAY_TOKEN,
        timeout=600,
    )
    prompt = build_prompt()
    print("正在通过 OpenClaw 下发任务（使用 main agent 的浏览器能力）…")
    print("Gateway:", GATEWAY_WS)
    print("任务长度:", len(prompt), "字符")
    print("-" * 40)

    conn = OpenClawClient.connect(**config.model_dump())
    async with (await conn) as client:
        agent = client.get_agent("main")
        # 先尝试 stream，只打印 assistant 文本（便于阅读）
        try:
            stream = await agent.execute_stream(prompt)
            full_text = []
            async for event in stream:
                if isinstance(event, dict):
                    payload = event.get("payload") or event
                    if isinstance(payload, dict) and "data" in payload:
                        d = payload["data"]
                        if isinstance(d, dict) and "text" in d:
                            full_text.append(d.get("delta") or d["text"])
            if full_text:
                print("".join(full_text))
            else:
                result = await agent.execute(prompt)
                print(result.content if result else "无返回内容")
        except Exception as e:
            print(f"Stream 异常: {e}")
            result = await agent.execute(prompt)
            print(result.content if result else "无返回内容")
        print("\n若 agent 只输出计划而未真正操作浏览器，可在 OpenClaw 控制台 (http://127.0.0.1:18789/) 中把同一任务粘贴给对话，或使用 tools/juejin/juejin_publish_article.py（独立 Playwright）在有显示器的机器上运行。")
    print("-" * 40)
    print("任务结束。")


if __name__ == "__main__":
    asyncio.run(main())
