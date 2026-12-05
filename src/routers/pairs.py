from typing import Annotated
import json
import logging
from time import perf_counter

from fastapi import APIRouter, Depends

from src.schemas.response import BaseResponse
from src.service.cache_service import RedisCacheService
from src.service.arl import AssociationRulesMiner


PAIR_CACHE_TIME = 86400


logging = logging.getLogger(__name__)
router = APIRouter(prefix="/api/pairs")


@router.get("/", response_model=BaseResponse)
async def get_pairs(
    cache_service: Annotated[RedisCacheService, Depends(RedisCacheService)],
    miner: Annotated[AssociationRulesMiner, Depends(AssociationRulesMiner)]
) -> BaseResponse:
    logging.info("Catch /api/pairs")
    start = perf_counter()
    user_cache = await cache_service.load("pairs_result")
    if user_cache:
        pairs = json.loads(user_cache)

        return BaseResponse(
            status="success",
            data=pairs,
            message=f"Association pairs fetched: unique_pairs={len(pairs)}",
        )
    pairs = await miner.get_pairs()

    await cache_service.save(pairs, "pairs_result", PAIR_CACHE_TIME)

    end = perf_counter()
    logging.info(f"get_pairs took {end - start} seconds")

    return BaseResponse(
        status="success",
        data=pairs,
        message=f"Association pairs fetched: unique_pairs={len(pairs)}",
    )


@router.get("/{product_id}", response_model=BaseResponse)
async def get_pairs_by_id(
    product_id: str,
    cache_service: Annotated[RedisCacheService, Depends(RedisCacheService)],
    miner: Annotated[AssociationRulesMiner, Depends(AssociationRulesMiner)]
) -> BaseResponse:
    logging.info(f"Catch /api/pairs/{product_id}")
    start = perf_counter()
    user_cache = await cache_service.load(f"pairs_result_{product_id}")
    if user_cache:
        pairs = json.loads(user_cache)
        return BaseResponse(
            status="success",
            data=pairs,
            message=f"Association pairs fetched: unique_pairs={len(pairs)}",
        )

    data = await miner.get_pairs()
    filtered_data: list[str] = []
    for pair in data:
        if product_id in pair[0]:
            filtered_data.append(pair[1])
            continue
        if product_id in pair[1]:
            filtered_data.append(pair[0])

    filtered_data = list(set(filtered_data))
    await cache_service.save(filtered_data, f"pairs_result_{product_id}", PAIR_CACHE_TIME)

    end = perf_counter()
    logging.info(f"get_pairs_by_id took {end - start} seconds")

    return BaseResponse(
        status="success",
        data=filtered_data,
        message=f"Related products fetched for '{product_id}'",
    )