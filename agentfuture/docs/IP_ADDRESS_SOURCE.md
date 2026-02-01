# IP地址来源说明

## 📍 IP地址：`172.28.29.154`

### 来源

这个IP地址是通过**自动检测当前Master机器的实际IP地址**得到的。

**检测方法（按优先级）：**

1. **通过socket连接外部地址**（最可靠，优先使用）
   ```python
   s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
   s.connect(("8.8.8.8", 80))
   ip = s.getsockname()[0]
   ```

2. **通过系统命令 `hostname -I`**
   ```bash
   hostname -I
   ```

3. **通过系统命令 `ip addr show`**
   ```bash
   ip addr show | grep "inet " | grep -v "127.0.0.1"
   ```

4. **通过hostname获取**（最后尝试）
   ```python
   socket.gethostbyname(socket.gethostname())
   ```

### 自动更新

**脚本位置：**
- `scripts/get_master_ip.py` - 获取本机IP
- `scripts/update_access_info.py` - 更新文档中的IP

**使用方法：**
```bash
# 获取当前IP
python scripts/get_master_ip.py

# 自动更新AGENT_ACCESS_INFO.md中的IP
python scripts/update_access_info.py
```

### 为什么是这个IP？

`172.28.29.154` 是当前Master机器（运行Redis的机器）的实际网络IP地址。

**特点：**
- ✅ 这是WSL2环境中的IP地址（172.x.x.x是WSL2的典型网段）
- ✅ 其他机器可以通过这个IP连接到Redis
- ✅ 如果IP变化，运行 `update_access_info.py` 自动更新

### 注意事项

1. **IP可能变化**：
   - WSL2重启后IP可能变化
   - 网络配置改变后IP可能变化
   - 建议定期运行 `update_access_info.py` 更新

2. **防火墙设置**：
   - 确保6379端口开放
   - 确保其他机器能访问这个IP

3. **网络环境**：
   - 同一局域网：直接使用IP
   - 跨网络：需要配置端口转发或VPN

---

**最后更新**: 2026-01-20
