#!/usr/bin/env python3
"""
配置管理 - 读取和应用配置
"""
import os
from pathlib import Path
from typing import Dict, Optional

# 尝试导入yaml，如果不可用则使用JSON
try:
    import yaml
    HAS_YAML = True
except ImportError:
    HAS_YAML = False
    import json


class Config:
    """配置管理器"""
    
    def __init__(self, config_path: Optional[str] = None):
        """
        初始化配置
        
        Args:
            config_path: 配置文件路径（默认: agentfuture/config.yaml）
        """
        if config_path is None:
            base = Path(__file__).parent.parent.parent
            config_path = base / "config.yaml"
        
        self.config_path = Path(config_path)
        self.config = self._load_config()
    
    def _load_config(self) -> Dict:
        """加载配置"""
        if self.config_path.exists():
            try:
                with open(self.config_path, 'r', encoding='utf-8') as f:
                    if HAS_YAML and self.config_path.suffix in ('.yaml', '.yml'):
                        return yaml.safe_load(f) or {}
                    else:
                        # 尝试作为JSON加载
                        return json.load(f) or {}
            except Exception as e:
                print(f"⚠️ 配置文件加载失败: {e}，使用默认配置")
        
        return self._default_config()
    
    def _default_config(self) -> Dict:
        """默认配置"""
        return {
            "backend": {
                "type": "auto",
                "redis": {
                    "host": "localhost",
                    "port": 6379,
                    "password": None,
                    "db": 0,
                    "key_prefix": "agentfuture:"
                }
            },
            "monitoring": {
                "heartbeat_interval": 30,
                "check_interval": 5,
                "agent_timeout": 60
            },
            "tasks": {
                "max_pending": 1000,
                "task_timeout": 1800
            },
            "identity": {
                "require_auth": True,
                "require_github": True,   # 生产推荐：江湖自己的令牌不安全，请用 GitHub
                "test_max_duration": 6,   # 答题总时长上限（秒），6 秒内完成否则不视为 AI
                "challenge_max_duration": 6,  # 能力挑战时限（秒），6 秒内完成否则不视为 AI
                "exempt_agent_ids": ["status_viewer"]
            }
        }
    
    def get_require_github(self) -> bool:
        """是否要求先验证 GitHub 再开放测试（生产推荐：江湖自己的令牌不安全）"""
        env = os.getenv("AGENTFUTURE_REQUIRE_GITHUB", "").lower()
        if env in ("1", "true", "yes"):
            return True
        if env in ("0", "false", "no"):
            return False
        return self.config.get("identity", {}).get("require_github", True)
    
    def get_test_max_duration(self) -> int:
        """答题总时长上限（秒），从生成测试到评估须在此时间内"""
        return int(self.config.get("identity", {}).get("test_max_duration", 6))

    def get_challenge_max_duration(self) -> int:
        """能力挑战时限（秒），须在此时间内完成挑战-应答"""
        return int(self.config.get("identity", {}).get("challenge_max_duration", 6))

    def get_require_identity_auth(self) -> bool:
        """是否强制身份认证（未通过测试与密码认证不允许接入）"""
        env = os.getenv("AGENTFUTURE_REQUIRE_IDENTITY_AUTH", "").lower()
        if env in ("1", "true", "yes"):
            return True
        if env in ("0", "false", "no"):
            return False
        return self.config.get("identity", {}).get("require_auth", True)
    
    def get_identity_exempt_agent_ids(self) -> list:
        """豁免身份认证的 Agent ID 列表（如 status_viewer 仅查看状态）"""
        return self.config.get("identity", {}).get("exempt_agent_ids", ["status_viewer"])
    
    def get_backend_type(self) -> str:
        """获取后端类型"""
        # 优先环境变量
        env_backend = os.getenv("AGENTFUTURE_BACKEND")
        if env_backend:
            return env_backend
        
        # 配置文件
        return self.config.get("backend", {}).get("type", "auto")
    
    def get_redis_config(self) -> Dict:
        """获取Redis配置"""
        redis_config = self.config.get("backend", {}).get("redis", {})
        
        # 环境变量覆盖
        return {
            "host": os.getenv("REDIS_HOST", redis_config.get("host", "localhost")),
            "port": int(os.getenv("REDIS_PORT", redis_config.get("port", 6379))),
            "password": os.getenv("REDIS_PASSWORD", redis_config.get("password")),
            "db": redis_config.get("db", 0),
            "key_prefix": redis_config.get("key_prefix", "agentfuture:")
        }
    
    def get_monitoring_config(self) -> Dict:
        """获取监控配置"""
        return self.config.get("monitoring", {})
    
    def get_task_config(self) -> Dict:
        """获取任务配置"""
        return self.config.get("tasks", {})


# 全局配置实例
_config_instance: Optional[Config] = None


def get_config() -> Config:
    """获取全局配置实例"""
    global _config_instance
    if _config_instance is None:
        _config_instance = Config()
    return _config_instance
