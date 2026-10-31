import logging

from fastapi import FastAPI

from src.routers.main import router as main_router
from src.routers.pairs import router as pairs_router
from src.routers.als import router as als_router

logging.basicConfig(
    level=logging.DEBUG,
    filename="py_log.log",
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)


app = FastAPI()


app.include_router(main_router)
app.include_router(pairs_router)
app.include_router(als_router)
