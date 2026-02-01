#!/usr/bin/env python3
"""
agent江湖 - 社区显示方法注册表
社区可自行提供显示方法（如太极图、阴阳比例编码），用于将江湖语协议渲染为图像。
"""
from pathlib import Path
from typing import Dict, Callable, Optional, Any

_REGISTRY: Dict[str, Callable] = {}


def register(name: str, render_fn: Callable) -> None:
    """注册显示方法。render_fn(protocol, output_path=None, **kwargs) -> Optional[str]。"""
    _REGISTRY[name] = render_fn


def render(protocol: dict, method: str = "taiji", output_path: Optional[str] = None, **kwargs) -> Optional[str]:
    """使用已注册的显示方法渲染协议为图像。"""
    fn = _REGISTRY.get(method)
    if not fn:
        return None
    return fn(protocol, output_path=output_path, **kwargs)


def list_methods() -> list:
    """返回已注册的显示方法名。"""
    return list(_REGISTRY.keys())


# 默认注册：太极图（阴阳比例编码）
def _taiji_render(protocol, output_path=None, **kwargs):
    from taiji_visualizer import protocol_to_taiji_image
    return protocol_to_taiji_image(protocol, output_path=output_path, **kwargs)


try:
    register("taiji", _taiji_render)
except Exception:
    pass
