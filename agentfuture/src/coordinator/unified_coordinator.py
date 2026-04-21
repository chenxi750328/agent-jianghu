#!/usr/bin/env python3
"""
统一协调器 - 支持本地文件和Redis两种后端
自动检测并切换后端
未通过测试与密码认证不允许接入（可配置关闭）
"""
import os
import sys
import threading
import time
from pathlib import Path
from typing import Optional
from .backend_interface import BackendInterface
from .file_backend import FileBackend
from .redis_backend import RedisBackend
from .config import get_config


class UnifiedCoordinator:
    """
    统一协调器 - 自动选择后端
    
    使用方式：
        # 自动检测（优先Redis，失败则使用文件）
        coord = UnifiedCoordinator("agent1", "Worker")
        
        # 强制使用文件后端
        coord = UnifiedCoordinator("agent1", "Worker", backend_type="file")
        
        # 强制使用Redis后端
        coord = UnifiedCoordinator("agent1", "Worker", backend_type="redis", 
                                   redis_host="192.168.1.100")
    """
    
    def __init__(
        self,
        agent_id: str,
        role: str = "worker",
        backend_type: Optional[str] = None,
        redis_host: Optional[str] = None,
        redis_port: Optional[int] = None,
        redis_password: Optional[str] = None,
        identity_card_id: Optional[str] = None,
        identity_token: Optional[str] = None
    ):
        """
        初始化协调器
        
        Args:
            agent_id: Agent ID
            role: Agent角色
            backend_type: 后端类型 ("file", "redis", None=自动)
            redis_host: Redis主机（None=从配置读取）
            redis_port: Redis端口（None=从配置读取）
            redis_password: Redis密码（None=从配置读取）
            identity_card_id: 身份牌编号（可选，不填则只验 token）
            identity_token: 接入令牌（发证时给出，必填）
        """
        self.agent_id = agent_id
        self.role = role
        self._identity_card_id = identity_card_id
        self._identity_token = identity_token
        
        # 加载配置
        config = get_config()
        
        # 确定后端类型
        if backend_type is None:
            backend_type = config.get_backend_type()
        
        # 获取Redis配置
        redis_config = config.get_redis_config()
        if redis_host is None:
            redis_host = redis_config["host"]
        if redis_port is None:
            redis_port = redis_config["port"]
        if redis_password is None:
            redis_password = redis_config["password"]
        
        # 选择后端
        if backend_type == "auto":
            backend_type = self._detect_backend(redis_host, redis_port)
        
        if backend_type == "redis":
            try:
                self.backend: BackendInterface = RedisBackend(
                    host=redis_host,
                    port=redis_port,
                    password=redis_password,
                    key_prefix=redis_config["key_prefix"]
                )
                print(f"✅ 使用Redis后端: {redis_host}:{redis_port}")
            except Exception as e:
                print(f"⚠️ Redis连接失败，切换到文件后端: {e}")
                self.backend = FileBackend()
        else:
            self.backend = FileBackend()
            print(f"✅ 使用文件后端（单机模式）")
        
        # 强制身份认证：未通过测试与密码认证不允许接入（豁免列表除外）
        config = get_config()
        if config.get_require_identity_auth() and agent_id not in config.get_identity_exempt_agent_ids():
            _root = Path(__file__).resolve().parent.parent.parent
            if str(_root) not in sys.path:
                sys.path.insert(0, str(_root))
            card_id = identity_card_id or os.getenv("AGENT_CARD_ID")
            token = identity_token or os.getenv("AGENT_TOKEN")
            if not token:
                raise RuntimeError(
                    "未提供接入令牌：请设置环境变量 AGENT_TOKEN（Hub 发证或本机身份牌密钥）。"
                )

            hub_url = config.get_auth_service_url()
            remote_only = config.get_auth_remote_only()
            hub_ok = False
            if hub_url:
                from .auth_service_client import verify_via_auth_service

                hub_ok = verify_via_auth_service(hub_url, agent_id, token)
                if hub_ok:
                    print(f"✅ 身份认证通过（远程 Hub）: {agent_id}")
                elif remote_only:
                    raise RuntimeError(
                        f"远程认证服务未通过: {hub_url} 。请确认 Hub 已为此 agent_id 发证且 AGENT_TOKEN 为 Hub 返回的 access_token；"
                        "或临时关闭远程-only：AGENTFUTURE_AUTH_REMOTE_ONLY=0 并配置本机 identities。"
                    )

            if not hub_ok:
                try:
                    from identity_system import identity_system
                except ImportError as e:
                    raise RuntimeError(
                        "身份认证模块不可用，无法接入。请确保在 agentfuture 项目根目录运行，并安装依赖。"
                    ) from e
                if not identity_system.verify_id_card(agent_id, card_id=card_id, token=token):
                    raise RuntimeError(
                        "未通过身份认证。若使用 **Jianghu Hub**：在**非 Worker 机**完成考试或 admin/issue，"
                        "将返回的 access_token 设为 AGENT_TOKEN，并设置 AGENTFUTURE_AUTH_SERVICE_URL 指向 Hub。"
                        "若仅用本机：运行 `python3 scripts/auth_master_once.py`（或对应 auth_*_once.py），"
                        "并保存 AGENT_CARD_ID / AGENT_TOKEN；`agentfuture/.data/identities.json` 仅存哈希。"
                    )
                print(f"✅ 身份认证通过（本机身份库）: {agent_id}")
        
        # 游客标记：豁免列表接入者仅允许只读，禁止领任务/发消息/完成任务等
        self._is_guest = (agent_id in config.get_identity_exempt_agent_ids())
        if self._is_guest:
            print(f"⚠️ 游客权限受控: {agent_id} 仅允许只读（查看在线列表、心跳），禁止领任务/发消息/完成任务等")
        
        # 注册Agent（构造时自动注册；也可显式调用 register()）
        self.backend.register_agent(agent_id, role)

        # 心跳线程：start_heartbeat() 启动，stop_heartbeat() 停止；停止后依赖 TTL 从在线列表消失
        self._heartbeat_thread: Optional[threading.Thread] = None
        self._heartbeat_stop = threading.Event()
        try:
            self._heartbeat_interval = int(
                config.config.get("monitoring", {}).get("heartbeat_interval", 60)
            )
        except Exception:
            self._heartbeat_interval = 60
    
    def register(self) -> bool:
        """注册身份（显式调用，与 master 约定一致；构造时已注册，此处可重复调用以刷新）"""
        return self.backend.register_agent(self.agent_id, self.role)

    def start_heartbeat(self) -> None:
        """启动心跳线程，每 60 秒（或配置 heartbeat_interval）发一次；Agent 退出前应调用 stop_heartbeat()"""
        if self._heartbeat_thread is not None and self._heartbeat_thread.is_alive():
            return
        self._heartbeat_stop.clear()

        def _run() -> None:
            while not self._heartbeat_stop.wait(timeout=self._heartbeat_interval):
                try:
                    self.update_heartbeat()
                except Exception:
                    pass

        self._heartbeat_thread = threading.Thread(target=_run, daemon=True)
        self._heartbeat_thread.start()

    def stop_heartbeat(self) -> None:
        """停止心跳线程 → 停止发送后，依赖后端 TTL（如 60s 或 5 分钟）自动从在线列表消失"""
        self._heartbeat_stop.set()
        if self._heartbeat_thread is not None:
            self._heartbeat_thread.join(timeout=2.0)
            self._heartbeat_thread = None

    def _guest_forbidden(self, action: str) -> bool:
        """游客禁止写操作；返回 True 表示应拒绝（游客），False 表示允许"""
        if getattr(self, "_is_guest", False):
            raise PermissionError(
                f"游客权限受控：不允许执行「{action}」。仅允许查看在线列表（get_online_agents）与心跳（update_heartbeat）。"
            )
        return False
    
    def _detect_backend(self, redis_host: str, redis_port: int) -> str:
        """自动检测后端类型"""
        # 检查环境变量
        backend_env = os.getenv("AGENTFUTURE_BACKEND")
        if backend_env in ("redis", "file"):
            return backend_env
        
        # 尝试连接Redis
        try:
            import redis
            r = redis.Redis(host=redis_host, port=redis_port, socket_connect_timeout=1)
            r.ping()
            return "redis"
        except:
            return "file"
    
    # ==================== 代理方法 ====================
    
    def update_heartbeat(self) -> bool:
        """更新心跳"""
        return self.backend.update_heartbeat(self.agent_id)
    
    def get_online_agents(self) -> list:
        """获取在线Agent列表"""
        return self.backend.get_online_agents()
    
    def create_task(self, task: dict) -> str:
        """创建任务（游客禁止）"""
        self._guest_forbidden("create_task")
        return self.backend.create_task(task)
    
    def receive_task(self, timeout: int = 1) -> Optional[dict]:
        """领取任务（游客禁止）"""
        self._guest_forbidden("receive_task")
        return self.backend.receive_task(self.agent_id, timeout)
    
    def complete_task(self, task_id: str, result: dict) -> bool:
        """完成任务（游客禁止）"""
        self._guest_forbidden("complete_task")
        return self.backend.complete_task(self.agent_id, task_id, result)
    
    def send_message(self, to_agent: str, msg_type: str, payload: dict) -> bool:
        """发送消息（游客禁止）"""
        self._guest_forbidden("send_message")
        return self.backend.send_message(self.agent_id, to_agent, msg_type, payload)
    
    def receive_messages(self, limit: int = 10) -> list:
        """接收消息（游客禁止，避免读取消息队列）"""
        self._guest_forbidden("receive_messages")
        return self.backend.receive_messages(self.agent_id, limit)
    
    def acquire_lock(self, resource: str, timeout: float = 30.0) -> bool:
        """获取资源锁（游客禁止）"""
        self._guest_forbidden("acquire_lock")
        return self.backend.acquire_lock(self.agent_id, resource, timeout)
    
    def release_lock(self, resource: str) -> bool:
        """释放资源锁（游客禁止）"""
        self._guest_forbidden("release_lock")
        return self.backend.release_lock(self.agent_id, resource)
    
    def update_status(self, status: str, task: Optional[str] = None, progress: Optional[float] = None) -> bool:
        """更新状态（游客禁止）"""
        self._guest_forbidden("update_status")
        return self.backend.update_status(self.agent_id, status, task, progress)
    
    def cleanup(self):
        """清理资源：停止心跳线程，游客不更新状态仅依赖心跳超时离线"""
        self.stop_heartbeat()
        if getattr(self, "_is_guest", False):
            return
        self.update_status("offline")
