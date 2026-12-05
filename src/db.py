import os
import logging

from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker
from sqlalchemy.pool import NullPool
from collections.abc import AsyncGenerator


logging = logging.getLogger(__name__)


database: str = os.getenv("DB_DATABASE") or ""
user: str = os.getenv("DB_USERNAME") or ""
password: str = os.getenv("DB_PASSWORD") or ""
host: str = "host.docker.internal"
port: int = int(os.getenv("DB_PORT") or 5432)
dsn: str = os.getenv("DATABASE_URL") or ""


engine = create_async_engine(
    dsn, 
    echo=True, 
    echo_pool="debug",
    poolclass=NullPool,
)


AsyncSessionFactory = async_sessionmaker(
    engine,
    expire_on_commit=False
)


async def get_session() -> AsyncGenerator[AsyncSession]:
    try:
        async with AsyncSessionFactory() as session:
            logging.info("Start db session")
            yield session
    finally:
        logging.info("End db session")
