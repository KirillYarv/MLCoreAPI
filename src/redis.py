import os
import logging

import redis.asyncio as redis
from collections.abc import AsyncGenerator


logging = logging.getLogger(__name__)


host: str = os.getenv("DEFAULT_URI") or ""
port: int = int(os.getenv("REDIS_PORT") or 6379)


async def create_redis() -> AsyncGenerator[redis.Redis]:
    client = redis.Redis(
        host=host,
        port=port,
        db=0,
    )
    logging.info("Start redis client")
    
    try:
        yield client
    finally:
        await client.aclose()
        logging.info("End redis client")


