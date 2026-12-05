import logging
from time import perf_counter
from typing import Annotated

from fastapi import Depends

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import text

from src.db import get_session


logging = logging.getLogger(__name__)


class ArlRepository:
    def __init__(
        self,
        session: Annotated[AsyncSession, Depends(get_session)]
    ) -> None:
        self.session = session

    async def get_transactions(
        self, transactions_postfix: str, limit: int = -1
    ) -> tuple[list[list[str]], float]:

        limit_str = ""
        if limit > 0:
            limit_str = f" limit {limit}"

        query: str = f"select \
                   	    t_dat, \
                        customer_id, \
                        string_agg(cast(article_id as text), '$$ ') \
                    from transactions{transactions_postfix} \
                    group by t_dat, customer_id{limit_str}"

        start = perf_counter()

        cursor = await self.session.execute(text(query))

        prod_ids: list[list[str]] = []
        while True:
            rows = cursor.fetchone()
            if not rows:
                break

            if len(rows[2].split("$$ ")) > 1:
                prod_ids.append(rows[2].split("$$ "))

        end = perf_counter()
        logging.info(
            f"get_transactions{transactions_postfix} took {end - start} seconds"
        )
        
        return prod_ids, end - start
