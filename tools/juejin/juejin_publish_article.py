#!/usr/bin/env python3
"""
掘金自动发文脚本：用 Playwright 打开浏览器，登录后发布《AG江湖介绍》文章。
账号密码从环境变量 JUJIN_USER、JUJIN_PASSWORD 读取，或从同目录 .env 加载。
运行前安装: pip install playwright && playwright install chromium
"""
import os
import re
import sys
from pathlib import Path

# 尝试从 .env 加载
env_path = Path(__file__).resolve().parent / ".env"
if env_path.exists():
    with open(env_path) as f:
        for line in f:
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))

USER = os.environ.get("JUJIN_USER", "").strip()
PASS = os.environ.get("JUJIN_PASSWORD", "").strip()
if not USER or not PASS:
    print("请设置环境变量 JUJIN_USER 和 JUJIN_PASSWORD，或在同目录 .env 中配置")
    sys.exit(1)

# 文章路径：环境变量 JUEJIN_ARTICLE_PATH 优先，否则仓库内 docs/personal-notes/AG江湖介绍_掘金文章.md
_base = Path(__file__).resolve().parent
_repo = _base.parent.parent
_ap = os.environ.get("JUEJIN_ARTICLE_PATH", "").strip()
ARTICLE_MD = Path(_ap) if _ap else (_repo / "docs/personal-notes/AG江湖介绍_掘金文章.md")
if not ARTICLE_MD.is_absolute():
    ARTICLE_MD = (_base / ARTICLE_MD).resolve()
if not ARTICLE_MD.exists():
    print(f"未找到文章文件: {ARTICLE_MD}")
    sys.exit(1)

TITLE = os.environ.get(
    "JUEJIN_TITLE",
    "当 AI Agent 有了江湖：AG江湖——多智能体协作的开源实践",
).strip()


def get_body_text():
    """去掉顶层 # 标题与引用块首行说明，返回正文"""
    raw = ARTICLE_MD.read_text(encoding="utf-8")
    lines = raw.strip().split("\n")
    if lines and lines[0].startswith("# "):
        lines = lines[1:]
    # 去掉紧跟的 > 引用说明行（推广技术文常见）
    while lines and (lines[0].strip().startswith(">") or lines[0].strip() == ""):
        lines = lines[1:]
    return "\n".join(lines).strip()


def main():
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        print("请先安装: pip install playwright && playwright install chromium")
        sys.exit(1)

    body = get_body_text()
    print(f"文章: {ARTICLE_MD}")
    print(f"标题: {TITLE}")
    print(f"文章长度: {len(body)} 字符")
    headless = os.environ.get("PLAYWRIGHT_HEADLESS", "").lower() in ("1", "true", "yes")
    if not headless and not os.environ.get("DISPLAY"):
        headless = True
        print("未检测到 DISPLAY，使用无头模式（若登录失败可本机设 PLAYWRIGHT_HEADLESS=0 并开显示器）")
    print("正在启动浏览器…（若有验证码无头模式会失败，需本机有头运行）")

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=headless)
        context = browser.new_context(locale="zh-CN", viewport={"width": 1280, "height": 900})
        page = context.new_page()
        body_filled = False
        publish_clicked = False

        try:
            page.goto("https://juejin.cn", wait_until="domcontentloaded", timeout=20000)
            page.wait_for_timeout(2000)

            # 查找并点击登录入口（常见文案）
            login_btn = page.locator("text=登录").or_(page.locator("text=登 录")).first
            if login_btn.count() == 0:
                login_btn = page.locator("[class*='login']").first
            if login_btn.count():
                login_btn.click()
                page.wait_for_timeout(2000)

            # 弹层内操作，避免 text=账号 匹配到 Feed 正文
            modal = page.locator(".auth-modal-box")
            try:
                modal.wait_for(state="visible", timeout=15000)
            except Exception:
                print("未出现登录弹层，请检查页面或稍后重试")
                raise

            # 切换到「密码登录」等（仅在弹层内匹配）
            pwd_tab = modal.get_by_text("密码登录", exact=True).or_(
                modal.get_by_text("账号密码", exact=True)
            )
            if pwd_tab.count():
                pwd_tab.first.click(force=True)
                page.wait_for_timeout(600)
            inputs = modal.locator(
                "input[type='text'], input[type='tel'], input[placeholder*='机'], input[placeholder*='邮箱'], input[placeholder*='账号']"
            )
            if inputs.count() >= 1:
                inputs.first.fill(USER)
            pw = modal.locator("input[type='password']")
            if pw.count():
                pw.first.fill(PASS)

            # 登录按钮在弹层内；外层「登录」入口会挡住子按钮的常规点击，用 force
            submit = modal.locator("button.login-button, button[type='submit']").filter(has_text=re.compile(r"登录|登\s*录"))
            if submit.count() == 0:
                submit = modal.locator("button.login-button, button[type='submit']")
            if submit.count():
                submit.first.click(force=True)
            page.wait_for_timeout(5000)

            sms = modal.locator("input[name='registerSmsCode'], input[placeholder*='验证码']")
            try:
                if sms.count() and sms.first.is_visible():
                    print("掘金要求短信/验证码，自动化无法完成。请用有头模式运行并在浏览器中验证，或改为手动发文。")
                    if headless:
                        sys.exit(2)
                    input("完成验证后按回车继续…")
            except Exception:
                pass

            # 若有验证码，此处会停住，用户需在浏览器中完成
            page.goto("https://juejin.cn/editor/drafts/new", wait_until="load", timeout=30000)
            page.wait_for_timeout(5000)
            if "passport" in page.url or "login" in page.url:
                print("写文章页仍要求登录（验证码/风控）。请在本机有头运行完成验证后再试。")
                if not headless:
                    input("登录成功后按回车继续…")
                page.goto("https://juejin.cn/editor/drafts/new", wait_until="load", timeout=30000)
                page.wait_for_timeout(5000)

            # 标题：掘金新版常见 input + placeholder
            title_el = page.locator(
                "input[placeholder*='标题'], [placeholder*='请输入标题'], .title-input, input[name='title']"
            ).first
            try:
                title_el.wait_for(state="visible", timeout=15000)
                title_el.fill(TITLE)
            except Exception:
                page.keyboard.type(TITLE, delay=30)
            page.wait_for_timeout(500)

            def pick_body_editor():
                # 按常见顺序尝试（含 Markdown 区 textarea）
                candidates = (
                    "textarea[placeholder*='内容']",
                    "textarea[placeholder*='markdown']",
                    "textarea",
                    ".ProseMirror",
                    "[contenteditable='true']",
                )
                for sel in candidates:
                    loc = page.locator(sel).first
                    try:
                        loc.wait_for(state="visible", timeout=4000)
                        return loc
                    except Exception:
                        continue
                return None

            editor = pick_body_editor()
            if editor is not None:
                editor.click()
                page.wait_for_timeout(400)
                chunk = 2000
                for i in range(0, len(body), chunk):
                    page.keyboard.insert_text(body[i : i + chunk])
                    page.wait_for_timeout(80)
                body_filled = True
            else:
                print("未找到正文编辑器，请手动粘贴正文后点击发布")
                if not headless:
                    input("按回车继续…")

            page.wait_for_timeout(2000)

            # 发布按钮
            publish_btn = page.locator("button:has-text('发布'), button:has-text('发 布')").first
            if publish_btn.count():
                publish_btn.click()
                publish_clicked = True
                page.wait_for_timeout(3000)
                print("已点击发布。若还有弹窗（分类/标签等），请在浏览器中勾选并确认发布。")
            else:
                print("未找到发布按钮，请手动点击发布。")

            if not headless:
                input("完成后按回车关闭浏览器…")
        finally:
            browser.close()

        if headless and not (body_filled and publish_clicked):
            print("无头模式下未完成填文或发布（多为登录/验证码拦截）。请在本机有头运行或人工在掘金发布。")
            sys.exit(3)


if __name__ == "__main__":
    main()
