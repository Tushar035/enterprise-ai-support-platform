import time
from uuid import UUID

from app.core.config import settings
from app.core.redis import redis_client


CONNECTIONS_KEY = "ws:global:connections"

ACQUIRE_SCRIPT = """
local key = KEYS[1]
local now = tonumber(ARGV[1])
local expiry = tonumber(ARGV[2])
local connection_id = ARGV[3]
local maximum = tonumber(ARGV[4])

redis.call("ZREMRANGEBYSCORE", key, "-inf", now)

if redis.call("ZCARD", key) >= maximum then
    return 0
end

redis.call("ZADD", key, expiry, connection_id)
redis.call("EXPIRE", key, ARGV[5])

return 1
"""

RENEW_SCRIPT = """
local key = KEYS[1]
local connection_id = ARGV[1]
local expiry = tonumber(ARGV[2])

if redis.call("ZSCORE", key, connection_id) == false then
    return 0
end

redis.call("ZADD", key, expiry, connection_id)
return 1
"""

RELEASE_SCRIPT = """
return redis.call("ZREM", KEYS[1], ARGV[1])
"""


async def acquire_connection(connection_id: UUID) -> bool:
    now = int(time.time())
    expiry = now + settings.ws_connection_lease_seconds

    result = await redis_client.eval(
        ACQUIRE_SCRIPT,
        1,
        CONNECTIONS_KEY,
        now,
        expiry,
        str(connection_id),
        settings.ws_global_max_connections,
        settings.ws_connection_lease_seconds * 2,
    )

    return bool(result)


async def renew_connection(connection_id: UUID) -> bool:
    expiry = int(time.time()) + settings.ws_connection_lease_seconds

    result = await redis_client.eval(
        RENEW_SCRIPT,
        1,
        CONNECTIONS_KEY,
        str(connection_id),
        expiry,
    )

    return bool(result)


async def release_connection(connection_id: UUID) -> None:
    await redis_client.eval(
        RELEASE_SCRIPT,
        1,
        CONNECTIONS_KEY,
        str(connection_id),
    )