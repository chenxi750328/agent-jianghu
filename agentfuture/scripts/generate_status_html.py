#!/usr/bin/env python3
"""
生成静态 HTML 状态页（可部署到 GitHub Pages 或本地打开）
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

if __name__ == "__main__":
    import importlib.util
    spec = importlib.util.spec_from_file_location("status_server", ROOT / "scripts" / "status_server.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    data = mod.get_status_data()
    html = mod.render_html(data)
    out = ROOT.parent / "docs" / "status.html"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(html, encoding="utf-8")
    print(f"✅ 已生成: {out}")
