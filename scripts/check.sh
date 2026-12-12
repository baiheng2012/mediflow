#!/usr/bin/env bash
# 检查所有服务端口是否在监听
for item in "5432:postgres" "6379:redis" "11434:ollama" "8080:gateway" "8081:appointment" "8082:user" "8001:triage" "8083:record" "8003:risk" "9092:kafka"; do
  port=${item%%:*}; name=${item##*:}
  if ss -ltn | grep -q ":${port}\b"; then echo "✅ $name ($port)"; else echo "❌ $name ($port) 未运行"; fi
done
