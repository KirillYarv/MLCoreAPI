import json
from typing import Annotated
from typing import Any, List

import redis.asyncio as redis

from fastapi import Depends

from src.redis import create_redis


class RedisCacheService():
    """Redis cache service implementation."""

    def __init__(
        self,
        redis_service: Annotated[redis.Redis, Depends(create_redis)]
    ) -> None:
        self.redis_service: redis.Redis = redis_service

    async def load_many(self, cache_paths: List[str]) -> List[Any]:
        data: List[Any] = []
        for cache_path in cache_paths:
            cached_part = await self.redis_service.get(cache_path)

            if cached_part is None:
                continue

            data.append(json.loads(cached_part))

        return data

    async def save(
        self, data: List[Any], cache_name: str, time_to_expire_s: int = 180
    ) -> None:
        await self.redis_service.set(
            cache_name, json.dumps(data, default=str), ex=time_to_expire_s
        )

    async def load(self, cache_name: str) -> Any:
        return await self.redis_service.get(cache_name)
