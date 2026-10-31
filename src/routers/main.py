import logging

from fastapi import APIRouter

from src.schemas.response import BaseResponse


router = APIRouter()


@router.get("/", response_model=BaseResponse)
def get_main():
    logging.info("Catch /")
    return BaseResponse(
        status="success",
        data={
            "service": "Market Basket Analysis API",
            "routes": [
                "/api/pairs",
                "/api/pairs/{product_id}",
                "/api/als/recommendations/{user_id}",
                "/api/als/refresh",
                "/db/isconnect",
            ],
        },
        message="Service is running",
    )
