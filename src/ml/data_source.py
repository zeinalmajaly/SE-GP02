"""Fetch the complete UCI dataset for model development without saving the raw file."""

from __future__ import annotations

from typing import Any

import pandas as pd
from ucimlrepo import fetch_ucirepo


UCI_DATASET_ID = 697
EXPECTED_RECORDS = 4424
TARGET_COLUMN = "Target"
EXPECTED_OUTCOMES = {"Dropout", "Enrolled", "Graduate"}


class DatasetFetchError(RuntimeError):
    """Raised when the complete dataset cannot be retrieved or validated."""


def load_uci_training_data() -> tuple[pd.DataFrame, pd.Series, dict[str, Any]]:
    """Fetch all UCI records and return features, target, and source metadata.

    This function is for model training/evaluation. It does not create a local
    CSV or change the application database. A small committed sample remains
    available for offline demos and tests.
    """
    try:
        dataset = fetch_ucirepo(id=UCI_DATASET_ID)
    except Exception as error:
        raise DatasetFetchError(
            "Could not fetch UCI dataset 697. Check the internet connection and try again."
        ) from error

    features = dataset.data.features.copy()
    target_data = dataset.data.targets.copy()
    if isinstance(target_data, pd.Series):
        target = target_data.copy()
    elif isinstance(target_data, pd.DataFrame) and target_data.shape[1] == 1:
        target = target_data.iloc[:, 0].copy()
    else:
        raise DatasetFetchError("UCI dataset 697 did not return exactly one target column.")
    target = target.rename(TARGET_COLUMN).reset_index(drop=True)
    features = features.reset_index(drop=True)

    if len(features) != EXPECTED_RECORDS or len(target) != EXPECTED_RECORDS:
        raise DatasetFetchError(
            f"Expected {EXPECTED_RECORDS} rows, received {len(features)} feature rows and {len(target)} target rows."
        )
    if features.empty:
        raise DatasetFetchError("The fetched UCI dataset contains no feature rows.")
    if target.isna().any():
        raise DatasetFetchError("The fetched UCI dataset contains missing target values.")
    actual_outcomes = set(target.astype(str).unique())
    if actual_outcomes != EXPECTED_OUTCOMES:
        raise DatasetFetchError("Unexpected target classes: " + ", ".join(sorted(actual_outcomes)))

    metadata = {
        "uci_id": UCI_DATASET_ID,
        "name": "Predict Students' Dropout and Academic Success",
        "records": len(features),
        "feature_count": len(features.columns),
        "target_column": TARGET_COLUMN,
    }
    return features, target, metadata
