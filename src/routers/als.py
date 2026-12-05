from typing import Annotated, Any
import json
import logging
from time import perf_counter

from fastapi import APIRouter, Depends, HTTPException

from src.schemas.response import BaseResponse
from src.service.cache_service import RedisCacheService
from src.service.als import AlternatingLeastSquaresService


logging = logging.getLogger(__name__)
router = APIRouter(prefix="/api/als")


@router.get("/recommendations/{user_id}", response_model=BaseResponse)
async def get_als_recommendations(
    user_id: str,
    cache_service: Annotated[RedisCacheService, Depends(RedisCacheService)],
    als_service: Annotated[AlternatingLeastSquaresService, Depends(AlternatingLeastSquaresService)],
    top_k: int = 12
):
    
    logging.info("Catch /api/als/recommendations/%s", user_id)
    start = perf_counter()

    user_cache = await cache_service.load(f"als_{user_id}")
    if user_cache:
        return BaseResponse(
            status="success",
            data=json.loads(user_cache),
            message=f"ALS recommendations fetched for user '{user_id}'",
        )

    try:
        recommendations = await als_service.get_recommendations(top_k=top_k)
    except RuntimeError as error:
        raise HTTPException(
            status_code=400,
            detail=f"gpu_unavailable: {error}"
        )

    user_recommendations: list[dict[str, Any]] = []
    for recommendation in recommendations:
        if str(recommendation.get("customer_id")) == str(user_id):
            user_recommendations.append(recommendation)

    if not user_recommendations:
        raise HTTPException(
            status_code=404,
            detail=f"user with {user_id} not found"
        )

    await cache_service.save(user_recommendations, f"als_{user_id}")

    end = perf_counter()
    logging.info(f"get_als_recommendations_by_name took {end - start} seconds")

    return BaseResponse(
        status="success",
        data=user_recommendations,
        message=f"ALS recommendations fetched for user '{user_id}'",
    )


@router.post("/refresh", response_model=BaseResponse)
async def refresh_als_recommendations(
    als_service: Annotated[AlternatingLeastSquaresService, Depends(AlternatingLeastSquaresService)]
):
    logging.info("Catch /api/als/refresh")
    start = perf_counter()
    try:
        await als_service.refresh_recommendations()
    except RuntimeError as error:
        raise HTTPException(
            status_code=500,
            detail=f"gpu_unviable: {str(error)}",
        )
    end = perf_counter()
    logging.info(f"refresh_als_recommendations took {end - start} seconds")
    return BaseResponse(
        status="success",
        data={},
        message="ALS recommendations were refreshed",
    )
