#!/bin/bash
# agent江湖 - Redis 自动备份脚本
# 建议通过 crontab 定时执行：0 2 * * * /path/to/backup_redis.sh

BACKUP_DIR="/var/backups/agentfuture"
DATE=$(date +%Y%m%d_%H%M%S)

echo "==================================="
echo "  agent江湖 - Redis 备份"
echo "==================================="

# 创建备份目录
mkdir -p "$BACKUP_DIR"

# 获取当前 LASTSAVE 时间
LAST_SAVE=$(redis-cli LASTSAVE)

# 触发后台保存
echo ""
echo "[1/3] 触发 Redis BGSAVE..."
redis-cli BGSAVE > /dev/null 2>&1

# 等待保存完成
echo "[2/3] 等待保存完成..."
TIMEOUT=60
ELAPSED=0
while [ $(redis-cli LASTSAVE) -eq $LAST_SAVE ]; do
    sleep 1
    ELAPSED=$((ELAPSED + 1))
    if [ $ELAPSED -ge $TIMEOUT ]; then
        echo "❌ 备份超时（${TIMEOUT}s），请检查 Redis 状态"
        exit 1
    fi
done

# 复制到备份目录
echo "[3/3] 复制备份文件..."
REDIS_DIR=$(redis-cli CONFIG GET dir | tail -1)
DUMP_FILE="$REDIS_DIR/dump.rdb"

if [ -f "$DUMP_FILE" ]; then
    cp "$DUMP_FILE" "$BACKUP_DIR/dump_$DATE.rdb"
    BACKUP_SIZE=$(du -h "$BACKUP_DIR/dump_$DATE.rdb" | cut -f1)
    echo "✅ 备份成功: $BACKUP_DIR/dump_$DATE.rdb ($BACKUP_SIZE)"
else
    echo "❌ 备份文件不存在: $DUMP_FILE"
    exit 1
fi

# 清理旧备份（保留最近 7 天）
echo ""
echo "清理旧备份（保留 7 天）..."
find "$BACKUP_DIR" -name "dump_*.rdb" -mtime +7 -delete
BACKUP_COUNT=$(find "$BACKUP_DIR" -name "dump_*.rdb" | wc -l)
echo "✅ 当前备份数: $BACKUP_COUNT"

echo ""
echo "==================================="
echo "✅ 备份完成"
echo "==================================="
