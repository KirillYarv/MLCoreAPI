from typing import Annotated, Any
import json
import logging
from time import perf_counter

from fastapi import APIRouter, Depends

from src.schemas.response import BaseResponse
from src.service.cache_service import RedisCacheService
from src.service.als import AlternatingLeastSquaresService


PAIR_CACHE_TIME = 86400

router = APIRouter(prefix="/api/als")


@router.get("/recommendations/{user_id}", response_model=BaseResponse)
def get_als_recommendations(
    user_id: str,
    cache_service: Annotated[RedisCacheService, Depends(RedisCacheService)],
    als_service: Annotated[AlternatingLeastSquaresService, Depends(AlternatingLeastSquaresService)],
    top_k: int = 12
) -> BaseResponse:
    
    logging.info("Catch /api/als/recommendations/%s", user_id)
    start = perf_counter()

    user_cache = cache_service.load(f"als_{user_id}")
    if user_cache:
        return BaseResponse(
            status="success",
            data=json.loads(user_cache),
            message=f"ALS recommendations fetched for user '{user_id}'",
        )

    try:
        recommendations = als_service.get_recommendations(top_k=top_k)
    except RuntimeError as error:
        return BaseResponse(
            status="error",
            data={"reason": "gpu_unavailable"},
            message=str(error),
        )

    user_recommendations: list[dict[str, Any]] = []
    for recommendation in recommendations:
        if str(recommendation.get("customer_id")) == str(user_id):
            user_recommendations.append(recommendation)

    if not user_recommendations:
        return BaseResponse(
            status="error",
            data={"reason": "user_not_found", "user_id": user_id},
            message=f"Recommendations for user '{user_id}' were not found",
        )

    cache_service.save(user_recommendations, f"als_{user_id}")

    end = perf_counter()
    logging.info(f"get_als_recommendations_by_name took {end - start} seconds")

    return BaseResponse(
        status="success",
        data=user_recommendations,
        message=f"ALS recommendations fetched for user '{user_id}'",
    )


@router.post("/refresh", response_model=BaseResponse)
def refresh_als_recommendations(
    als_service: Annotated[AlternatingLeastSquaresService, Depends(AlternatingLeastSquaresService)],
    top_k: int = 12
):
    logging.info("Catch /api/als/refresh")
    start = perf_counter()
    try:
        recommendation_count = als_service.refresh_recommendations(top_k=top_k)
    except RuntimeError as error:
        return BaseResponse(
            status="error",
            data={"reason": "gpu_unavailable"},
            message=str(error),
        )
    end = perf_counter()
    logging.info(f"refresh_als_recommendations took {end - start} seconds")
    return BaseResponse(
        status="success",
        data={"users_count": recommendation_count, "top_k": top_k},
        message="ALS recommendations were refreshed",
    )
