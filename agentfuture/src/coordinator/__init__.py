"""
Agent协调器模块
支持单机（文件）和多机（Redis）两种后端
"""
from .unified_coordinator import UnifiedCoordinator
from .file_backend import FileBackend
from .redis_backend import RedisBackend
from .backend_interface import BackendInterface

__all__ = [
    "UnifiedCoordinator",
    "FileBackend",
    "RedisBackend",
    "BackendInterface"
]
