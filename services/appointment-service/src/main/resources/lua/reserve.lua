-- ============================================================
-- 预约扣减脚本（原子操作）
-- Redis 执行 Lua 脚本期间不会被其他命令打断，
-- 所以"判重 + 判库存 + 扣减"三步合一，天然线程安全，不需要加锁。
--
-- KEYS[1] = 库存 key，如 schedule:stock:1   （String，剩余号数）
-- KEYS[2] = 已预约集合 key，如 schedule:booked:1  （Set，存 patientId）
-- ARGV[1] = 患者 ID
--
-- 返回值：
--    1 = 预约成功
--   -1 = 该患者已预约过
--   -2 = 号源已满
--   -3 = 库存 key 不存在（Redis 数据未预热，需要从数据库加载）
-- ============================================================
if redis.call('SISMEMBER', KEYS[2], ARGV[1]) == 1 then
    return -1
end

local stock = tonumber(redis.call('GET', KEYS[1]))
if stock == nil then
    return -3
end
if stock <= 0 then
    return -2
end

redis.call('DECR', KEYS[1])            -- 库存减 1
redis.call('SADD', KEYS[2], ARGV[1])   -- 记录该患者已预约
return 1
