#!/usr/bin/env bash
# 等 HiveServer2 就绪（启动较慢，约 1~2 分钟），然后执行建表脚本
set -euo pipefail
source "$(dirname "$0")/_common.sh"
echo "等待 HiveServer2 ..."
for i in $(seq 1 60); do
  $C exec -T hive-server $BEELINE -e "show databases;" >/dev/null 2>&1 && break
  sleep 5; [ "$i" = 60 ] && { echo "超时：docker logs --tail 50 bd-hive"; exit 1; }
done
$C exec -T hive-server $BEELINE -f /work/ods.sql >/dev/null
$C exec -T hive-server $BEELINE -e "show tables in ods;"
