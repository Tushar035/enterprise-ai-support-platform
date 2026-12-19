
from redis.asyncio import Redis

from app.core.config import settings


# Create one asynchronous Redis client for this process.
redis_client = Redis.from_url(
    settings.redis_url,
    decode_responses=True,
    socket_connect_timeout=5,
    socket_timeout=5,
    health_check_interval=30,
)


async def check_redis_connection():
    """
    Verify that Redis is reachable.
    """

    return await redis_client.ping()


async def close_redis_connection():
    """
    Close Redis connections during application shutdown.
    """

    await redis_client.aclose()
