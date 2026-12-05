import json
import logging
from pathlib import Path
from time import perf_counter
from typing import Any, Annotated

from fastapi import Depends

import numpy as np
import pandas as pd
from implicit.gpu.als import AlternatingLeastSquares
from scipy.sparse import coo_matrix, csr_matrix, load_npz, save_npz

from src.repository.als_repository import AlsRepository


logging = logging.getLogger(__name__)


class AlternatingLeastSquaresService:
    """ALS-based recommendation service with file cache and multiprocessing."""

    def __init__(
        self,
        als_repo: Annotated[AlsRepository, Depends(AlsRepository)],
        cache_prefix: str = "data_for_als",
        factors: int = 20,
        regularization: float = 0.01,
        iterations: int = 20,
        pool_processes: int = 3,
    ) -> None:
        self.als_repo = als_repo
        self.cache_prefix = cache_prefix
        self.factors = factors
        self.regularization = regularization
        self.iterations = iterations
        self.pool_processes = pool_processes

    async def refresh_recommendations(self) -> None:
        for artifact_path in self._artifact_paths().values():
            if artifact_path.exists():
                artifact_path.unlink()

        await self._calculate_recommendations()

    async def get_recommendations(self, top_k: int) -> list[dict[str, Any]]:
        if self._has_model_artifacts():
            logging.info(
                "ALS artifacts found. Loading model and generating recommendations."
            )
            return self._generate_recommendations_from_artifacts(top_k=top_k)

        await self._calculate_recommendations()

        return self._generate_recommendations_from_artifacts(top_k=top_k)

    async def _set_count_user_item(self) -> None:
        self.all_users_count = await self.als_repo.get_count("customers", "customer_id")
        self.all_items_count = await self.als_repo.get_count("articles", "article_id")

    def _artifact_paths(self) -> dict[str, Path]:
        """Return filesystem paths for persisted ALS artifacts."""
        return {
            "model": Path(f"{self.cache_prefix}_model.npz"),
            "mappings": Path(f"{self.cache_prefix}_mappings.json"),
            "user_items": Path(f"{self.cache_prefix}_user_items.npz"),
        }

    def _has_model_artifacts(self) -> bool:
        """Check whether all required ALS artifacts already exist."""
        paths = self._artifact_paths()
        return all(path.exists() for path in paths.values())

    def _save_model_artifacts(
        self,
        model: AlternatingLeastSquares,
        user_dict: dict[int, Any],
        item_dict: dict[int, Any],
        user_items_matrix: csr_matrix,
    ) -> None:
        paths = self._artifact_paths()
        model.save(str(paths["model"]))

        mappings_payload = {
            "user_dict": {str(idx): user_id for idx, user_id in user_dict.items()},
            "item_dict": {str(idx): item_id for idx, item_id in item_dict.items()},
        }
        with open(paths["mappings"], "w", encoding="utf-8") as file:
            json.dump(mappings_payload, file, default=str)

        save_npz(paths["user_items"], user_items_matrix)

    def _load_model_artifacts(
        self,
    ) -> tuple[AlternatingLeastSquares, dict[int, Any], dict[int, Any], csr_matrix]:
        paths = self._artifact_paths()
        model = AlternatingLeastSquares.load(str(paths["model"]))

        with open(paths["mappings"], "r", encoding="utf-8") as file:
            mappings_payload = json.load(file)

        user_dict = {
            int(idx): user_id for idx, user_id in mappings_payload["user_dict"].items()
        }
        item_dict = {
            int(idx): item_id for idx, item_id in mappings_payload["item_dict"].items()
        }
        user_items_matrix = load_npz(paths["user_items"]).tocsr()
        return model, user_dict, item_dict, user_items_matrix

    def _generate_recommendations_from_artifacts(
        self, top_k: int
    ) -> list[dict[str, Any]]:
        model, user_dict, item_dict, user_items_matrix = self._load_model_artifacts()
        return self._build_recommendations(
            model=model,
            user_items_matrix=user_items_matrix,
            user_dict=user_dict,
            item_dict=item_dict,
            top_k=top_k,
        )

    async def _get_repository_data(self, transactions_postfix: str) -> pd.DataFrame:
        data = await self.als_repo.get_user_item_interactions(transactions_postfix)

        logging.info("Make dataframe")

        chunk_df = pd.DataFrame(
            data,
            columns=["t_dat", "customer_id", "article_id"],
        )

        del data

        chunk_df["t_dat"] = pd.to_datetime(chunk_df["t_dat"])

        logging.debug("chunk_df%s shape: %s", transactions_postfix, chunk_df.shape)

        return chunk_df

    async def _calculate_recommendations(self) -> None:
        self._validate_gpu_configuration()
        await self._set_count_user_item()

        table_postfixes = [
            "_2019_11",
            "_2020_03",
            "_2020_05",
        ]
        interactions_df = pd.DataFrame(columns=["t_dat", "customer_id", "article_id"])
        interactions_df["t_dat"] = pd.to_datetime(interactions_df["t_dat"])

        fetch_start = perf_counter()

        for postfix in table_postfixes:
            interactions_df = pd.concat([
                interactions_df, 
                await self._get_repository_data(postfix)
            ])

        fetch_end = perf_counter()
        
        logging.info(
            "ALS data fetch multiprocessing completed in %.3f sec",
            fetch_end - fetch_start,
        )

        if interactions_df.empty:
            return

        logging.info("Sorting interactions_df by t_dat")
        interactions_df = interactions_df.sort_values(by="t_dat")
        logging.debug("First element after sorting: %s", interactions_df.iloc[0])

        logging.debug(f"interactions_df shape: {interactions_df.shape}")

        interactions_df = self._filter_data(
            interactions_df, user_count=10, item_count=20
        )
        logging.info(f"filtered interactions_df shape: {interactions_df.shape}")

        self._train_single_model(interactions_df=interactions_df)

    def _filter_data(
        self, df: pd.DataFrame, user_count: int = 10, item_count: int = 20
    ) -> pd.DataFrame:
        item_counts = df.groupby("article_id")["customer_id"].count()
        pop_items = item_counts[item_counts >= item_count]
        df = df[df["article_id"].isin(pop_items.index)]

        user_counts = df.groupby("customer_id")["article_id"].count()
        pop_users = user_counts[user_counts >= user_count]
        df = df[df["customer_id"].isin(pop_users.index)].copy()
        return df

    def _train_single_model(
        self,
        interactions_df: pd.DataFrame,
    ) -> None:
        logging.info("training single ALS model")
        train_start = perf_counter()

        model = AlternatingLeastSquares(
            factors=self.factors,
            regularization=self.regularization,
            iterations=self.iterations,
        )

        logging.info("codes interactions_df")

        user_codes = interactions_df["customer_id"].unique().tolist()
        item_codes = interactions_df["article_id"].unique().tolist()
        user_dict = dict(list(enumerate(user_codes)))
        item_dict = dict(list(enumerate(item_codes)))

        user_map = {u: idx for idx, u in user_dict.items()}
        item_map = {i: idx for idx, i in item_dict.items()}

        interactions_df["user_idx"] = interactions_df["customer_id"].map(user_map)
        interactions_df["item_idx"] = interactions_df["article_id"].map(item_map)

        del user_codes, item_codes, user_map, item_map

        matrix = self._to_user_item_coo(interactions_df).tocsr()
        
        logging.info("matrix shape: %s", matrix.shape)

        del interactions_df

        model.fit(matrix)
        logging.info("model fitted")

        self._save_model_artifacts(
            model=model,
            user_dict=user_dict,
            item_dict=item_dict,
            user_items_matrix=matrix,
        )
        logging.info("ALS model artifacts saved")

        del matrix

        train_end = perf_counter()
        logging.info(
            "ALS single-process train completed in %.3f sec",
            train_end - train_start,
        )

    def _build_recommendations(
        self,
        model: AlternatingLeastSquares,
        user_items_matrix: csr_matrix,
        user_dict: dict[int, Any],
        item_dict: dict[int, Any],
        top_k: int,
    ) -> list[dict[str, Any]]:
        """Build top-k recommendations for all users from trained model artifacts."""
        candidate_users = np.where(user_items_matrix.getnnz(axis=1) > 0)[0].astype(
            np.int32
        )
        if candidate_users.size == 0:
            return []

        item_indices, scores = model.recommend(
            candidate_users,
            user_items_matrix[candidate_users],
            N=top_k,
            filter_already_liked_items=True,
        )

        recs_df = pd.DataFrame(
            {
                "user_idx": candidate_users,
                "item_idx": item_indices.tolist(),
                "score": scores.tolist(),
            }
        ).explode(["item_idx", "score"])

        recs_df["customer_id"] = recs_df["user_idx"].map(user_dict)
        recs_df["article_id"] = recs_df["item_idx"].map(item_dict)
        recs_df["score"] = recs_df["score"].astype(float)

        recs_by_user: list[dict[str, Any]] = []
        for customer_id, group in recs_df.groupby("customer_id"):
            recommendations = [
                {"article_id": int(row["article_id"]), "score": float(row["score"])}
                for _, row in group.iterrows()
                if pd.notna(row["article_id"])
            ]
            recs_by_user.append(
                {"customer_id": customer_id, "recommendations": recommendations}
            )

        return recs_by_user

    def _to_user_item_coo(self, df: pd.DataFrame) -> coo_matrix:
        """Turn a dataframe with transactions into a COO sparse items x users matrix"""
        row = df["user_idx"].values
        col = df["item_idx"].values
        data = np.ones(df.shape[0])

        coo = coo_matrix(
            (data, (row, col)), shape=(self.all_users_count, self.all_items_count)
        )
        return coo


    def _validate_gpu_configuration(self) -> None:
        """
        Raises:
            RuntimeError: If GPU mode is requested but CUDA backend is unavailable.
        """

        try:
            from implicit import gpu as implicit_gpu
        except Exception as error:
            raise RuntimeError(
                "GPU check failed: implicit GPU module is unavailable. "
                "Install CUDA-enabled dependencies and run container with GPU access."
            ) from error

        has_cuda = bool(getattr(implicit_gpu, "HAS_CUDA", False))
        if not has_cuda:
            raise RuntimeError(
                "GPU is required for ALS, but CUDA is not available. "
                "Install NVIDIA driver + CUDA runtime and start container with '--gpus all'."
            )
