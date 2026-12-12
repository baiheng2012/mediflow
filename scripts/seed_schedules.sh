#!/usr/bin/env bash
# ============================================================
# 为 12 个科室造未来 3 天的号源（每科每天上午/下午各一个，每个 8 个号）
# 前置：网关、user-service、appointment-service 已启动
# 注意：重复执行会重复创建，演示环境无所谓；要清空可 docker compose down -v 后重来
# ============================================================
set -euo pipefail
GW=${GATEWAY:-http://localhost:8080}

# 管理员登录取 token（创建排班需要 ADMIN 或 DOCTOR 角色）
TOKEN=$(curl -s -X POST "$GW/api/auth/login" -H 'Content-Type: application/json' \
  -d '{"username":"admin","password":"admin123"}' | jq -r .token)
[ -z "$TOKEN" ] || [ "$TOKEN" = "null" ] && { echo "登录失败，请检查服务是否启动"; exit 1; }

# 科室:医生姓名
ITEMS=("内科:张明" "外科:李强" "儿科:王芳" "妇产科:赵敏" "骨科:陈刚" "眼科:刘洋"
       "耳鼻喉科:周亮" "皮肤科:吴静" "神经内科:郑浩" "心血管内科:孙伟" "消化内科:钱俊" "呼吸内科:冯雪")

count=0
for offset in 1 2 3; do
  DATE=$(date -d "+${offset} day" +%F)          # 明天、后天、大后天
  for item in "${ITEMS[@]}"; do
    dept=${item%%:*}; doctor=${item##*:}        # 按冒号拆分
    for slot in 上午 下午; do
      code=$(curl -s -o /dev/null -w "%{http_code}" -X POST "$GW/api/schedules" \
        -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' \
        -d "{\"doctorName\":\"${doctor}医生\",\"department\":\"${dept}\",\"scheduleDate\":\"${DATE}\",\"timeSlot\":\"${slot}\",\"totalQuota\":8}")
      [ "$code" = "200" ] && count=$((count+1)) || echo "失败: $dept $DATE $slot -> HTTP $code"
    done
  done
done
echo "完成，共创建 $count 个号源（预期 72）"