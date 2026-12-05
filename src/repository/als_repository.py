import logging
from time import perf_counter
from typing import Annotated

from fastapi import Depends

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import text

from src.db import get_session


logging = logging.getLogger(__name__)


class AlsRepository:
    def __init__(
        self,
        session: Annotated[AsyncSession, Depends(get_session)]
    ) -> None:
        self.session = session

    async def get_user_item_interactions(
        self, transactions_postfix: str
    ) -> list[tuple[str, str, int]]:
        query = f"""
            select
                t_dat,
                customer_id,
                article_id
            from transactions{transactions_postfix}
        """
        start = perf_counter()
        result: list[tuple[str, str, int]] = []

        cursor = await self.session.execute(text(query))

        while True:
            rows = cursor.fetchone()
            
            if not rows:
                break
            result.append(list(rows))

        end = perf_counter()
        logging.info(
            "data transactions%s for als took %.3f seconds",
            transactions_postfix,
            end - start,
        )

        return result
        

    async def get_count(self, table_name: str, column_name: str) -> int:
        query = f"""
            select
                count(distinct {column_name})
            from {table_name}
        """
        result: int = 0

        start = perf_counter()
    
        cursor = await self.session.execute(text(query))

        fetched = cursor.scalar()
        result = fetched if fetched is not None else 0

        end = perf_counter()

        logging.info(f"get_count took {end - start} seconds for {table_name}")

        return result
