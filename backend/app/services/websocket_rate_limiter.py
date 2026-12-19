
from app.core.config import settings
from app.core.redis import redis_client


RATE_LIMIT_SCRIPT = """
local current = redis.call("INCR", KEYS[1])

if current == 1 then
    redis.call("EXPIRE", KEYS[1], ARGV[1])
end

return current
"""


async def allow_websocket_message(
    user_id: str,
    conversation_id: str,
) -> bool:
    key = f"ws:rate:{user_id}:{conversation_id}"

    current_count = await redis_client.eval(
        RATE_LIMIT_SCRIPT,
        1,
        key,
        settings.ws_rate_limit_window_seconds,
    )

    return int(current_count) <= settings.ws_rate_limit_messages
