import asyncio
import logging
from multiprocessing import Pool
from time import perf_counter
from collections.abc import Generator

from apyori import apriori

from src.repository.arl_repository import ArlRepository
from src.db import get_session


logging = logging.getLogger(__name__)


async def _get_repository_data(transactions_postfix: str) -> tuple[list[list[str]], float]:
        session = get_session()
        arl_repo: ArlRepository = ArlRepository(await anext(session))
        transactions, time = await arl_repo.get_transactions(transactions_postfix)

        return transactions, time


def _get_results(transactions_postfix: str) -> tuple[float, float, list[tuple[str, str, float, float, float]]]:
    common_start = perf_counter()
    
    transactions, time = asyncio.run(_get_repository_data(transactions_postfix))

    start = perf_counter()
    rules = apriori(
        transactions=transactions,
        min_support=0.000363,
        min_confidence=0.02,
        min_lift=3,
        min_length=2,
        max_length=2,
    )
    end = perf_counter()

    apriori_time = end - start

    logging.info(
        f"Calculation apriori{transactions_postfix} time: {apriori_time} seconds\n"
    )

    del transactions

    rules_list = list(rules)

    pairs: list[tuple[str, str, float, float, float]] = []
    for rule in rules_list:
        items = tuple(rule.items)
        if len(items) < 2:
            continue

        pairs.append(
            (
                str(items[0]),
                str(items[1]),
                float(rule.support),
                max(float(stat.confidence) for stat in rule.ordered_statistics),
                max(float(stat.lift) for stat in rule.ordered_statistics),
            )
        )

    common_end = perf_counter()

    logging.info(
        f"Common time for {transactions_postfix}: {common_end - common_start} seconds"
    )

    return time, apriori_time, pairs


class AssociationRulesMiner:
    def __init__(
        self,
        cache_dir: str = "",
        cache_prefix: str = "data_for_arl",
    ):
        self._cache_dir = cache_dir
        self._cache_prefix = cache_prefix

    async def get_pairs(self) -> list[tuple[str, str, float, float, float]]:
        data: list[tuple[str, str, float, float, float]] = []

        try:
            for p in self._calculate_rules():
                data.extend(p)
        except StopIteration:
            data = self._get_unique_products(data)
            self._log_pairs_metrics(data)

        return data

    def _get_unique_products(
        self, pairs: list[tuple[str, str, float, float, float]]
    ) -> list[tuple[str, str, float, float, float]]:
        unique_pairs_map: dict[tuple[str, str], tuple[str, str, float, float, float]] = {}

        for pair in pairs:
            if len(pair) != 5:
                continue
            pair_key: tuple[str, str] = tuple([str(pair[0]), str(pair[1])])
            if pair_key not in unique_pairs_map:
                unique_pairs_map[pair_key] = (
                    pair_key[0],
                    pair_key[1],
                    pair[2],
                    pair[3],
                    pair[4],
                )
        unique_pairs: list[tuple[str, str, float, float, float]] = list(unique_pairs_map.values())

        return unique_pairs

    def _calculate_rules(self) -> Generator[list[tuple[str, str, float, float, float]]]:
        query_time = 0
        apriori_time = 0
        transactions_postfixes = [
            "_2018_09",
            "_2019_03",
            "_2019_05",
            "_2019_09",
            "_2019_11",
            "_2020_03",
            "_2020_05",
        ]
        with Pool(processes=3) as pool:
            start = perf_counter()

            r = pool.imap(_get_results, transactions_postfixes)
            for result in r:
                query_time += result[0]
                apriori_time += result[1]
                    
                yield result[2]

            end = perf_counter()

        logging.info(f"sql_query took {query_time} seconds")
        logging.info(f"apriopi multythread took {apriori_time} seconds")
        logging.info(f"Total time: {end - start} seconds")


    def _log_pairs_metrics(
        self, pairs: list[tuple[str, str, float, float, float]]
    ) -> None:
        """Log aggregate ARL recommendation metrics for final pair list."""
        total_pairs = len(pairs)
        unique_products = set[str]()
        support_values: list[float] = []
        confidence_values: list[float] = []
        lift_values: list[float] = []

        for pair in pairs:

            if len(pair) >= 2:
                unique_products.add(str(pair[0]))
                unique_products.add(str(pair[1]))
            if len(pair) >= 5:
                try:
                    support_values.append(float(pair[2]))
                    confidence_values.append(float(pair[3]))
                    lift_values.append(float(pair[4]))
                except (TypeError, ValueError):
                    continue

        avg_support = (
            sum(support_values) / len(support_values) if support_values else 0.0
        )
        avg_confidence = (
            sum(confidence_values) / len(confidence_values)
            if confidence_values
            else 0.0
        )
        avg_lift = sum(lift_values) / len(lift_values) if lift_values else 0.0

        logging.info(
            "ARL pairs summary | total_pairs=%d | unique_products=%d | support=%f | confidence=%f | lift=%f",
            total_pairs,
            len(unique_products),
            avg_support,
            avg_confidence,
            avg_lift,
        )
