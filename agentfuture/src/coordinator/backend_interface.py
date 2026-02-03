#!/usr/bin/env python3
"""
后端接口定义 - 统一的多机通信接口
支持本地文件和Redis两种后端

版本兼容性设计（v2.1.2+）：
- 接口方法签名保持稳定，新增参数用 **kwargs 或可选参数
- 消息/任务格式中 protocol_version 字段可选，缺失默认 "1.0"
- 未知字段忽略、缺失字段用默认值
- 实现类应遵循 PROTOCOL.md 中的「版本兼容规则」
"""
from abc import ABC, abstractmethod
from typing import Dict, List, Optional, Any

# 协议版本常量
PROTOCOL_VERSION = "2.1.2"
MIN_COMPATIBLE_VERSION = "1.0"


class BackendInterface(ABC):
    """
    后端接口 - 所有后端必须实现
    
    版本兼容性：
    - 新增方法应提供默认实现或标记为可选
    - 方法签名变更需向后兼容（新增参数需有默认值）
    """
    
    @abstractmethod
    def register_agent(self, agent_id: str, role: str) -> bool:
        """注册Agent"""
        pass
    
    @abstractmethod
    def update_heartbeat(self, agent_id: str) -> bool:
        """更新心跳"""
        pass
    
    @abstractmethod
    def get_online_agents(self) -> List[Dict]:
        """获取在线Agent列表"""
        pass
    
    @abstractmethod
    def create_task(self, task: Dict) -> str:
        """创建任务"""
        pass
    
    @abstractmethod
    def receive_task(self, agent_id: str, timeout: int = 1) -> Optional[Dict]:
        """领取任务"""
        pass
    
    @abstractmethod
    def complete_task(self, agent_id: str, task_id: str, result: Dict) -> bool:
        """完成任务"""
        pass
    
    @abstractmethod
    def send_message(self, from_agent: str, to_agent: str, msg_type: str, payload: Dict) -> bool:
        """发送消息"""
        pass
    
    @abstractmethod
    def receive_messages(self, agent_id: str, limit: int = 10) -> List[Dict]:
        """接收消息"""
        pass
    
    @abstractmethod
    def acquire_lock(self, agent_id: str, resource: str, timeout: float = 30.0) -> bool:
        """获取资源锁"""
        pass
    
    @abstractmethod
    def release_lock(self, agent_id: str, resource: str) -> bool:
        """释放资源锁"""
        pass
    
    @abstractmethod
    def update_status(self, agent_id: str, status: str, task: Optional[str] = None, progress: Optional[float] = None) -> bool:
        """更新Agent状态"""
        pass
