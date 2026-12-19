import time
from uuid import UUID

from app.core.config import settings
from app.core.redis import redis_client

CONNECTIONS_KEY = "ws:global:connections"

# Redis Lua makes prune + capacity check + acquire atomic across all app instances.
ACQUIRE_SCRIPT = '''
local key = KEYS[1]
local now = tonumber(ARGV[1])
local expiry = tonumber(ARGV[2])
local cid = ARGV[3]
local maximum = tonumber(ARGV[4])
redis.call("ZREMRANGEBYSCORE", key, "-inf", now)
if redis.call("ZSCORE", key, cid) == false and redis.call("ZCARD", key) >= maximum then
  return 0
end
redis.call("ZADD", key, expiry, cid)
redis.call("EXPIRE", key, ARGV[5])
return 1
'''
RENEW_SCRIPT = '''
if redis.call("ZSCORE", KEYS[1], ARGV[1]) == false then return 0 end
redis.call("ZADD", KEYS[1], ARGV[2], ARGV[1])
redis.call("EXPIRE", KEYS[1], ARGV[3])
return 1
'''
RELEASE_SCRIPT = 'return redis.call("ZREM", KEYS[1], ARGV[1])'


async def acquire_connection(connection_id: UUID) -> bool:
    now = int(time.time())
    return bool(await redis_client.eval(
        ACQUIRE_SCRIPT, 1, CONNECTIONS_KEY, now,
        now + settings.ws_connection_lease_seconds,
        str(connection_id), settings.ws_global_max_connections,
        settings.ws_connection_lease_seconds * 3,
    ))


async def renew_connection(connection_id: UUID) -> bool:
    return bool(await redis_client.eval(
        RENEW_SCRIPT, 1, CONNECTIONS_KEY, str(connection_id),
        int(time.time()) + settings.ws_connection_lease_seconds,
        settings.ws_connection_lease_seconds * 3,
    ))


async def release_connection(connection_id: UUID) -> None:
    await redis_client.eval(RELEASE_SCRIPT, 1, CONNECTIONS_KEY, str(connection_id))
