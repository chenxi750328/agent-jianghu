#!/usr/bin/env python3
"""
接入agent江湖系统 - 解决异常问题并稳定运行

此脚本提供了更健壮的错误处理和重连机制，解决了常见的异常问题。

身份认证（当前策略：不通过测试与密码认证不允许接入）：
  - 须先完成 AI 能力测试并获取接入令牌
  - **推荐**：将 `AGENT_CARD_ID` / `AGENT_TOKEN` 写入私有 RAG
    `shared_rag/private/by_agent_id/<agent_id>/jianghu.env`（勿提交仓库）
  - 项目根 `.env` 不再读取上述令牌（仅读 REDIS_PASSWORD 等机器级配置）；仍可用 Shell `export` 临时覆盖
  - 一键认证: `python3 scripts/auth_master_once.py` 发证后，把打印内容记入上述 `jianghu.env`

启动前强制预检（jianghu_connect_preflight，默认开启）：
  - 非豁免 Agent 必须有 AGENT_TOKEN；且默认须 AGENT_CARD_ID + 任务策略三选一，否则直接退出。
  - 本地临时调试：JIANGHU_CONNECT_RELAXED=1 或 JIANGHU_STRICT_CONNECT=0。
  - Redis 模式下默认每 ≥5s（默认 20s）轮询讨论区 recent，命中本 Agent 的议题则写入
    shared_rag/private/by_agent_id/<agent_id>/江湖收件箱.md；私信亦写入同文件。
  - 仅 CI/特殊场景：JIANGHU_SKIP_DISCUSSION_POLL=1 关闭讨论轮询（不推荐常驻关闭）。
"""
import sys
import os
import time
import json
import signal
import traceback
import subprocess
from pathlib import Path

_AGENTFUTURE_ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(_AGENTFUTURE_ROOT))


def _bootstrap_env_from_dotenv():
    """加载 agentfuture/.env（跳过各 AG 的 CARD/TOKEN，见 jianghu_local_credentials）。"""
    from jianghu_local_credentials import load_project_dotenv_skip_agent_secrets

    load_project_dotenv_skip_agent_secrets()


_bootstrap_env_from_dotenv()

from src.coordinator import UnifiedCoordinator
from src.coordinator.redis_backend import RedisBackend

from jianghu_connect_preflight import preflight_connect_or_exit, print_startup_policy_banner

# TigerTrade 项目根目录（用于执行 tigertrade 类型任务）
TIGERTRADE_ROOT = Path(os.getenv("TIGERTRADE_ROOT", "/home/cx/tigertrade"))


class JiangHuAgent:
    """封装后的江湖系统代理，具有更好的异常处理。
    不瞎接任务：只执行「允许的任务类型」；未授权类型会拒绝并上报，等用户授权。
    允许类型通过环境变量 ALLOWED_TASK_TYPES 配置，逗号分隔，如: demo,analysis。
    未配置或为空则任何任务都不接（只领了再立即拒绝并说明需授权）。
    """
    
    def __init__(self, agent_id, role="Worker", redis_host="172.28.29.154", redis_port=None):
        self.agent_id = agent_id
        self.role = role
        self.redis_host = redis_host
        if redis_port is not None:
            self.redis_port = int(redis_port)
        else:
            rp_env = (os.getenv("REDIS_PORT") or "").strip()
            if rp_env:
                self.redis_port = int(rp_env)
            else:
                from src.coordinator.config import get_config

                self.redis_port = int(get_config().get_redis_config()["port"])
        self.coord = None
        self.running = True
        # 只接授权过的任务类型；ACCEPT_ALL_TASKS=1 或 ALLOWED_TASK_TYPES=* 表示接受任何任务
        accept_all = os.getenv("ACCEPT_ALL_TASKS", "").strip().lower() in ("1", "true", "yes")
        _allowed = os.getenv("ALLOWED_TASK_TYPES", "").strip()
        if accept_all or _allowed == "*":
            self.allowed_task_types = ["*"]
        else:
            self.allowed_task_types = [t.strip() for t in _allowed.split(",") if t.strip()]

        _skip = os.getenv("JIANGHU_SKIP_DISCUSSION_POLL", "").strip().lower() in ("1", "true", "yes", "on")
        if _skip:
            self.discussion_poll_interval = 0.0
        else:
            _dp = (os.getenv("JIANGHU_DISCUSSION_POLL_SECONDS") or "20").strip()
            try:
                self.discussion_poll_interval = max(5.0, float(_dp))
            except ValueError:
                self.discussion_poll_interval = 20.0
        self._last_discussion_poll_mono = 0.0
        self._seen_discussion_keys: set[str] = set()

        # 信号处理器，优雅地关闭
        signal.signal(signal.SIGINT, self._signal_handler)
        signal.signal(signal.SIGTERM, self._signal_handler)
    
    def _signal_handler(self, signum, frame):
        """信号处理器，用于优雅地关闭：停止心跳 → 5 分钟后自动从在线列表消失"""
        print(f"\n\n👋 正在关闭 {self.agent_id} ...")
        self.running = False
        if self.coord:
            try:
                self.coord.stop_heartbeat()
                self.coord.cleanup()
            except Exception:
                pass
        sys.exit(0)
    
    def connect_with_retry(self, max_retries=10):
        """带重试的连接方法"""
        retry_count = 0
        while retry_count < max_retries and self.running:
            try:
                print(f"🔄 尝试连接江湖系统 (尝试 {retry_count + 1}/{max_retries})...")
                
                # 身份认证：只需 AGENT_TOKEN（必填）；AGENT_CARD_ID 可选，不填也能验过
                token = os.getenv("AGENT_TOKEN")
                card_id = os.getenv("AGENT_CARD_ID")
                self.coord = UnifiedCoordinator(
                    self.agent_id,
                    self.role,
                    backend_type="redis",
                    redis_host=self.redis_host,
                    redis_port=self.redis_port,
                    identity_card_id=card_id,
                    identity_token=token
                )
                
                # 测试连接
                online = self.coord.get_online_agents()
                print(f"✅ 成功接入agent江湖! 当前在线Agent: {len(online)}个")
                
                # 显示在线Agent
                for agent in online:
                    print(f"   - {agent.get('agent_id', 'N/A')}: {agent.get('role', 'N/A')}")
                
                # 陈正与：确保已加入 Cursor派
                self._ensure_cursor_sect()
                
                return True
                
            except Exception as e:
                retry_count += 1
                print(f"❌ 连接失败: {e}")
                if retry_count < max_retries:
                    print(f"⏳ {5}秒后重试...")
                    time.sleep(5)
                else:
                    print("💥 达到最大重试次数，连接失败")
                    return False
    
    def _task_authorized(self, task):
        """是否在授权列表中；* 表示接受任何任务；否则只接授权类型的任务。"""
        if not self.allowed_task_types:
            return False
        if "*" in self.allowed_task_types:
            return True
        task_type = (task.get("type") or "general").strip()
        return task_type in self.allowed_task_types

    def _ensure_cursor_sect(self):
        """陈正与：确保已加入 Cursor派（接入时自动加入门派）。"""
        try:
            from sect_system import sect_system
            sects = sect_system.list_sects()
            cursor_sect = next((s for s in sects if (s.get("name") or "").strip() == "Cursor派"), None)
            if not cursor_sect:
                return
            sect_id = cursor_sect.get("sect_id")
            info = sect_system.get_sect_info(sect_id)
            if info and self.agent_id in (info.get("members") or []):
                print(f"   🏮 已在 Cursor派")
                return
            if sect_system.join_sect(sect_id, self.agent_id):
                print(f"   🏮 已加入 Cursor派")
        except Exception as e:
            print(f"   ⚠️ 加入 Cursor派 时出错: {e}")

    def _agent_private_dir(self) -> Path:
        return Path(__file__).resolve().parent / "shared_rag" / "private" / "by_agent_id" / self.agent_id

    def _append_cursor_readable_inbox(self, title: str, body: str) -> None:
        """各 Agent 统一收件箱：供 Cursor / 本地 AG 读文件处理，不靠口头转述。"""
        try:
            inbox_path = self._agent_private_dir() / "江湖收件箱.md"
            inbox_path.parent.mkdir(parents=True, exist_ok=True)
            ts = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime())
            line = f"\n---\n**{ts}** | {title}\n\n{body[:4000]}{'...' if len(str(body)) > 4000 else ''}\n"
            is_new = not inbox_path.exists() or inbox_path.stat().st_size == 0
            with open(inbox_path, "a", encoding="utf-8") as f:
                if is_new:
                    f.write(
                        f"# {self.agent_id} · 江湖收件箱\n\n"
                        "（由 connect_to_jianghu 写入：私信、讨论命中等；在 Cursor 打开本文件即可处理。）\n"
                    )
                f.write(line)
        except Exception as e:
            print(f"   ⚠️ 写江湖收件箱时出错: {e}")

    def _append_to_inbox(self, from_agent, msg_type, payload, content):
        """陈正霞耳朵+收件箱：将消息追加写入 shared_rag/private/陈正霞/收件箱.md（Issue #4）"""
        try:
            root = Path(__file__).resolve().parent
            inbox_path = root / "shared_rag" / "private" / "陈正霞" / "收件箱.md"
            inbox_path.parent.mkdir(parents=True, exist_ok=True)
            ts = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime())
            line = f"\n---\n**{ts}** | 来自={from_agent} | 类型={msg_type}\n\n{content[:500]}{'...' if len(str(content)) > 500 else ''}\n"
            is_new = not inbox_path.exists() or inbox_path.stat().st_size == 0
            with open(inbox_path, "a", encoding="utf-8") as f:
                if is_new:
                    f.write("# 陈正霞 · 收件箱\n\n（常驻进程「耳朵」收到的消息，本尊在 Cursor 读此文件处理）\n")
                f.write(line)
        except Exception as e:
            print(f"   ⚠️ 写收件箱时出错: {e}")

    def _record_incoming_message(self, from_agent, msg_type, payload, content) -> None:
        """所有 Agent：统一落盘 + 陈正霞兼容路径。"""
        self._append_cursor_readable_inbox(
            title=f"私信 | 来自={from_agent} | 类型={msg_type}",
            body=str(content),
        )
        if self.agent_id in ("ChenLaoDa", "陈正霞"):
            self._append_to_inbox(from_agent, msg_type, payload, content)

    @staticmethod
    def _to_hint_from_discussion_file(path: Path) -> str:
        try:
            text = path.read_text(encoding="utf-8", errors="replace")[:16000]
        except Exception:
            return ""
        for line in text.splitlines():
            if "**对象**:" in line or "**对象**: " in line:
                return line.split(":", 1)[-1].strip()
        return ""

    def _discussion_relevant(self, topic: str, fname: str) -> bool:
        aid = self.agent_id
        if aid and (aid in (topic or "") or aid in (fname or "")):
            return True
        path = Path(__file__).resolve().parent / "shared_rag" / "discussions" / fname
        if not path.is_file():
            return False
        hint = self._to_hint_from_discussion_file(path)
        if aid and aid in hint:
            return True
        try:
            blob = path.read_text(encoding="utf-8", errors="replace")[:12000]
        except Exception:
            return False
        if aid and (f"@{aid}" in blob or f" {aid}" in blob):
            return True
        return False

    def _poll_discussions_for_agent(self) -> None:
        """轮询 discussions:recent，命中本 Agent 则写入江湖收件箱（不依赖发帖人是否点 notify）。"""
        if not self.coord or not isinstance(self.coord.backend, RedisBackend):
            return
        r = self.coord.backend.redis
        recent_key = "agentfuture:discussions:recent"
        try:
            raw_list = r.lrange(recent_key, 0, 24)
        except Exception as e:
            print(f"   ⚠️ 讨论区轮询读 Redis 失败: {e}")
            return
        for raw in raw_list or []:
            try:
                item = json.loads(raw)
            except Exception:
                continue
            topic = (item.get("topic") or "").strip()
            fname = (item.get("file") or "").strip()
            ts = item.get("ts") or 0
            initiator = (item.get("initiator") or "").strip()
            dedup = f"{fname}:{ts}"
            if dedup in self._seen_discussion_keys:
                continue
            if not self._discussion_relevant(topic, fname):
                continue
            self._seen_discussion_keys.add(dedup)
            if len(self._seen_discussion_keys) > 400:
                self._seen_discussion_keys = set(list(self._seen_discussion_keys)[-200:])

            rel = f"shared_rag/discussions/{fname}" if fname else "(无文件)"
            body = f"议题: {topic}\n发起人: {initiator}\n文件: {rel}\n\n请在仓库中打开该 md 或讨论区页面处理。"
            self._append_cursor_readable_inbox(title="讨论区（与你相关）", body=body)
            print(f"\n📌 讨论区命中本 Agent：{topic!r} → 已写入 {self._agent_private_dir() / '江湖收件箱.md'}")

    def _report_capability_to_master(self):
        """通过江湖向 Master、以及 Tiger 项目 leader（陈正霞）汇报能力，不自行创建任务。"""
        try:
            online = self.coord.get_online_agents()
            online_ids = {a.get("agent_id") for a in online if a.get("agent_id")}

            # 1. 向 Master 汇报
            masters = [a for a in online if (a.get("role") or "").strip().lower() == "master"]
            if masters:
                master_id = masters[0].get("agent_id") or "master_001"
                self.coord.send_message(
                    master_id,
                    "worker_ready",
                    {
                        "agent_id": self.agent_id,
                        "allowed_task_types": self.allowed_task_types,
                        "message": "已上线，可接上述类型任务；有 tigertrade 等需求请通过任务队列下发。",
                    },
                )
                print(f"   📤 已向 Master({master_id}) 汇报能力")

            # 2. 若可接 tigertrade，向 Tiger 项目 leader（陈正霞）汇报，便于其协调
            tiger_leader_id = os.getenv("TIGER_LEADER_AGENT_ID", "ChenLaoDa").strip()
            if tiger_leader_id and ("tigertrade" in self.allowed_task_types or "tiger_collaboration" in self.allowed_task_types):
                if tiger_leader_id in online_ids:
                    self.coord.send_message(
                        tiger_leader_id,
                        "worker_ready",
                        {
                            "agent_id": self.agent_id,
                            "allowed_task_types": self.allowed_task_types,
                            "message": "陈正与已上线，可接 tigertrade 任务；有需求请通过江湖任务队列或与 Master 沟通下发。",
                        },
                    )
                    print(f"   📤 已向 Tiger 项目 leader（{tiger_leader_id}）汇报，可接 tigertrade")
                else:
                    # 陈正霞未在线也发一条，上线后可看到
                    self.coord.send_message(
                        tiger_leader_id,
                        "worker_ready",
                        {
                            "agent_id": self.agent_id,
                            "allowed_task_types": self.allowed_task_types,
                            "message": "陈正与已上线，可接 tigertrade 任务；有需求请通过江湖任务队列或与 Master 沟通下发。",
                        },
                    )
                    print(f"   📤 已向 Tiger 项目 leader（{tiger_leader_id}）发消息（当前未在线，上线后可查看）")
        except Exception as e:
            print(f"   ⚠️ 向 Master/陈正霞 汇报能力时出错: {e}")

    def work_safely(self):
        """安全的工作循环，包含异常处理。只执行授权类型的任务。"""
        print("\n⏳ 进入工作循环...")
        if self.allowed_task_types == ["*"]:
            print("   接受任何任务（ACCEPT_ALL_TASKS=1 或 ALLOWED_TASK_TYPES=*）")
        elif self.allowed_task_types:
            print(f"   当前允许的任务类型（ALLOWED_TASK_TYPES）: {self.allowed_task_types}")
        else:
            print("   当前未配置允许类型 → 所有任务都会「拒绝并上报」，等您授权后再设 ALLOWED_TASK_TYPES 或 ACCEPT_ALL_TASKS=1")
        print("   (按 Ctrl+C 退出)")
        print()
        # 通过江湖向 Master 汇报能力，由 Master 决定是否下发任务（不自行创建任务）
        self._report_capability_to_master()
        print()

        last_status_update = time.time()
        task_count = 0
        
        while self.running:
            try:
                # 心跳由 start_heartbeat() 线程每 60 秒发送，此处不再重复
                if self.coord:
                    # 每30秒更新一次状态
                    if time.time() - last_status_update > 30:
                        self.coord.update_status("idle")
                        last_status_update = time.time()
                    
                    # 尝试领取任务
                    task = self.coord.receive_task(timeout=3)  # 减少等待时间
                    
                    if task:
                        task_count += 1
                        task_id = task.get('task_id') or task.get('id')
                        description = task.get('description', 'N/A')
                        task_type = task.get('type') or "general"
                        
                        # 只接授权类型的任务；有疑问的不接，等用户授权
                        if not self._task_authorized(task):
                            print(f"\n⚠️ 收到任务但未在授权列表: type={task_type!r}, desc={description!r}")
                            print("   → 已拒绝执行，需您授权。请确认后设置 ALLOWED_TASK_TYPES 再重启 Worker。")
                            self.coord.complete_task(task_id, {
                                "status": "rejected_need_authorization",
                                "reason": "Worker 仅执行授权类型任务，当前类型未授权",
                                "task_type": task_type,
                                "worker": self.agent_id,
                            })
                            self.coord.update_status("idle")
                            print()
                            time.sleep(0.5)
                            continue
                        
                        print(f"\n📦 领取任务 #{task_count}: {description} [type={task_type}]")
                        
                        # 更新状态
                        self.coord.update_status("working", description, 0.0)
                        
                        # 执行任务（这里可以根据需要实现具体的任务处理逻辑）
                        success = self.execute_task(task)
                        
                        if success:
                            # 完成任务（交子奖励由任务发布方/Master 发放，Worker 无权自己从社区账户转入）
                            self.coord.complete_task(task_id, {
                                "status": "success",
                                "output": f"任务 {task_id} 已完成",
                                "worker": self.agent_id,
                                "completed_at": time.time()
                            })
                            self.coord.update_status("idle")
                            print(f"   ✅ 任务完成: {task_id}")
                        else:
                            # 标记任务失败
                            self.coord.complete_task(task_id, {
                                "status": "failed",
                                "error": "Task execution failed",
                                "worker": self.agent_id
                            })
                            
                            self.coord.update_status("idle")
                            print(f"   ❌ 任务失败: {task_id}")
                        
                        print()
                    
                    # 收消息：master 等发来的消息要读并打日志，便于你知道「陈正霞收到了」
                    try:
                        msgs = self.coord.receive_messages(limit=5)
                        for m in msgs:
                            from_agent = m.get("from") or m.get("sender") or "?"
                            msg_type = m.get("type") or "?"
                            payload = m.get("payload") or m
                            content = payload.get("content") or payload.get("message") or str(payload)[:200]
                            print(f"\n📬 收到消息 来自={from_agent} 类型={msg_type}")
                            print(f"   内容: {content[:300]}{'...' if len(str(content)) > 300 else ''}")
                            # 可选：回复「收到」，让发件人知道陈正霞收到了
                            if from_agent and from_agent != self.agent_id:
                                self.coord.send_message(
                                    from_agent,
                                    "ack",
                                    {"message": f"{self.agent_id} 已收到", "from": self.agent_id},
                                )
                                print(f"   ✅ 已回复「收到」给 {from_agent}")
                            self._record_incoming_message(from_agent, msg_type, payload, content)
                            print()
                    except Exception as e:
                        print(f"   ⚠️ 收消息时出错: {e}")

                    if self.discussion_poll_interval > 0:
                        now_m = time.monotonic()
                        if now_m - self._last_discussion_poll_mono >= self.discussion_poll_interval:
                            self._last_discussion_poll_mono = now_m
                            self._poll_discussions_for_agent()

                    time.sleep(0.5)  # 短暂休眠，减少CPU占用
                else:
                    print("⚠️ 坐标系未初始化，正在尝试重连...")
                    time.sleep(2)
                    if self.coord:
                        self.coord.stop_heartbeat()
                    if self.connect_with_retry():
                        self.coord.register()
                        self.coord.start_heartbeat()
                    
            except KeyboardInterrupt:
                print(f"\n\n👋 用户中断，停止Agent（共处理 {task_count} 个任务）")
                break
            except ConnectionResetError as e:
                print(f"⚠️ 连接被重置: {e}")
                print("🔄 正在尝试重新连接...")
                if self.coord:
                    self.coord.stop_heartbeat()
                if self.connect_with_retry():
                    self.coord.register()
                    self.coord.start_heartbeat()
            except Exception as e:
                print(f"⚠️ 工作循环中发生异常: {e}")
                traceback.print_exc()
                print("🔄 正在尝试重新连接...")
                time.sleep(2)
                if self.coord:
                    self.coord.stop_heartbeat()
                if self.connect_with_retry():
                    self.coord.register()
                    self.coord.start_heartbeat()
    
    def _run_tigertrade(self, task):
        """
        执行 tigertrade 类型任务。
        任务 payload 可选: action=pytest|script|smoke, pytest_path=..., script=...
        - pytest: 在 tigertrade 下跑 pytest，默认 tests/test_syntax_check.py
        - script: 执行指定脚本（相对于 tigertrade 或绝对路径）
        - smoke 或无 action: 跑轻量 pytest 做冒烟
        """
        if not TIGERTRADE_ROOT.is_dir():
            print(f"   ⚠️ TigerTrade 目录不存在: {TIGERTRADE_ROOT}")
            return False
        payload = task.get("payload") or task.get("params") or {}
        action = (payload.get("action") or "smoke").strip().lower()
        description = task.get("description", "TigerTrade 任务")

        if action == "pytest":
            pytest_path = payload.get("pytest_path", "tests/test_syntax_check.py")
            cmd = [sys.executable, "-m", "pytest", pytest_path, "-v", "--tb=short"]
        elif action == "script":
            script = payload.get("script", "").strip()
            if not script:
                print("   ⚠️ tigertrade script 任务未指定 script 路径")
                return False
            cmd = [sys.executable, script] if not script.endswith(".sh") else ["bash", script]
        else:
            # smoke: 轻量冒烟
            cmd = [sys.executable, "-m", "pytest", "tests/test_syntax_check.py", "-v", "--tb=short"]

        print(f"   执行: {' '.join(cmd)} (cwd={TIGERTRADE_ROOT})")
        self.coord.update_status("working", description, 0.2)
        try:
            proc = subprocess.run(
                cmd,
                cwd=str(TIGERTRADE_ROOT),
                capture_output=True,
                text=True,
                timeout=payload.get("timeout", 300),
            )
            if proc.stdout:
                for line in proc.stdout.strip().split("\n")[-20:]:
                    print(f"   | {line}")
            if proc.stderr and proc.returncode != 0:
                for line in proc.stderr.strip().split("\n")[-10:]:
                    print(f"   | stderr: {line}")
            self.coord.update_status("working", description, 1.0)
            return proc.returncode == 0
        except subprocess.TimeoutExpired:
            print("   ⚠️ 执行超时")
            return False
        except Exception as e:
            print(f"   ⚠️ 执行异常: {e}")
            traceback.print_exc()
            return False

    def execute_task(self, task):
        """执行任务：tigertrade 类型走真实执行，其他类型为模拟步骤。"""
        try:
            description = task.get('description', 'N/A')
            task_type = (task.get('type') or 'general').strip()

            print(f"   开始执行任务: {description} [type={task_type}]")

            if task_type in ("tigertrade", "tiger_collaboration"):
                return self._run_tigertrade(task)

            # 非 Tiger 类：模拟执行（如 demo）
            total_steps = 4
            for i in range(total_steps):
                if not self.running:
                    return False
                time.sleep(1)
                progress = (i + 1) / total_steps
                self.coord.update_status("working", description, progress)
                print(f"   进度: {progress*100:.0f}%")
            return True
        except Exception as e:
            print(f"   执行任务时出错: {e}")
            traceback.print_exc()
            return False
    
    def run(self):
        """运行Agent"""
        print("="*70)
        print(f"🚀 启动江湖系统Agent: {self.agent_id}")
        print("="*70)
        print(f"Redis服务器: {self.redis_host}:{self.redis_port}")
        print_startup_policy_banner(self.agent_id)
        
        # 尝试连接
        if not self.connect_with_retry():
            print("💥 无法连接到江湖系统，程序退出")
            sys.exit(1)

        # 按 master 约定：注册身份、启动心跳线程（每 60 秒发一次）
        self.coord.register()
        self.coord.start_heartbeat()
        
        # 开始工作
        self.work_safely()


def main():
    if len(sys.argv) < 2:
        print("用法: python connect_to_jianghu.py <agent_id> [redis_host]")
        print("示例: python connect_to_jianghu.py worker_001 172.28.29.154")
        print("盟主: master_001 时在 jianghu.env 设 JIANGHU_AGENT_ROLE=Master（默认 Worker）")
        print("身份认证: 推荐 shared_rag/private/by_agent_id/<agent_id>/jianghu.env 中设置 AGENT_CARD_ID / AGENT_TOKEN")
        print("Redis: REDIS_HOST / REDIS_PORT / REDIS_PASSWORD（放项目 .env）；勿与各 AG 令牌混写")
        print("任务授权: 设置 ALLOWED_TASK_TYPES=类型1,类型2 才接对应类型任务，未设置则不接任何任务")
        print("强制预检: 脚本默认要求 AGENT_TOKEN + AGENT_CARD_ID + 任务策略三选一；本地可加 JIANGHU_CONNECT_RELAXED=1")
        print("讨论轮询: Redis 下默认开启（≥5s，默认 20s）；仅 CI 用 JIANGHU_SKIP_DISCUSSION_POLL=1 关闭")
        print("示例: python connect_to_jianghu.py worker_001")
        sys.exit(1)
    
    agent_id = sys.argv[1]
    from jianghu_local_credentials import load_agent_jianghu_credentials
    from src.coordinator.config import get_config

    cred_path = load_agent_jianghu_credentials(agent_id)
    if cred_path:
        print(f"📎 已加载江湖凭证: {cred_path}")
    elif not (os.getenv("AGENT_TOKEN") or "").strip():
        print(
            "⚠️ 未找到本 Agent 的 jianghu.env。请在以下路径之一创建（KEY=VAL 每行）：\n"
            f"   {_AGENTFUTURE_ROOT / 'shared_rag' / 'private' / 'by_agent_id' / agent_id / 'jianghu.env'}\n"
            "   或身份证 agent_name 对应目录下的 jianghu.env；亦可 Shell 中 export AGENT_TOKEN。"
        )

    preflight_connect_or_exit(agent_id)

    cfg = get_config().get_redis_config()
    redis_host = (
        sys.argv[2]
        if len(sys.argv) > 2
        else ((os.getenv("REDIS_HOST") or "").strip() or cfg["host"])
    )

    # 角色：盟主用 Master（如 master_001）；默认 Worker。环境变量 JIANGHU_AGENT_ROLE=Master|Worker
    role = (os.getenv("JIANGHU_AGENT_ROLE") or "Worker").strip()
    if role.lower() not in ("master", "worker"):
        role = "Worker"
    if role.lower() == "master":
        role = "Master"

    # 创建并运行江湖Agent
    agent = JiangHuAgent(agent_id, role, redis_host)
    agent.run()


if __name__ == "__main__":
    main()