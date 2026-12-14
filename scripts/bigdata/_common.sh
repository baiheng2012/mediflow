# 公共变量：所有脚本在仓库根目录下运行 compose
ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)
cd "$ROOT"
C="docker compose -p mediflow-bd -f docker-compose.bigdata.yml"
TABLES="patients encounters conditions observations medications"
BEELINE="/opt/hive/bin/beeline -u jdbc:hive2://localhost:10000/ -n hive --silent=true --outputformat=csv2"
