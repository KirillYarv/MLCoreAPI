import logging

from contextlib import asynccontextmanager

from fastapi import FastAPI

from src.routers.main import router as main_router
from src.routers.pairs import router as pairs_router
from src.routers.als import router as als_router
from src.db import engine

logging.basicConfig(
    level=logging.DEBUG,
    filename="py_log.log",
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)


@asynccontextmanager
async def lifespan(app: FastAPI):
    try:
        logging.info('Service start')
        yield
    finally:
        logging.info('Service shutdown')
        await engine.dispose()


app = FastAPI(lifespan=lifespan)


app.include_router(main_router)
app.include_router(pairs_router)
app.include_router(als_router)
