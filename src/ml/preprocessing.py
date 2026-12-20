"""Validated, leakage-aware preprocessing for the UCI student outcome data.

The transformer is deliberately separate from model selection. Fit it on the
training partition only, then retain that fitted pipeline for validation,
testing, and inference.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.impute import SimpleImputer
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from sklearn.model_selection import train_test_split

from src.ml.data_source import (
    EXPECTED_OUTCOMES,
    TARGET_COLUMN,
    load_uci_training_data,
)


RANDOM_SEED = 42
OUTCOME_ORDER = ("Dropout", "Enrolled", "Graduate")

# Features available by the proposed end-of-first-semester prediction landmark.
# Integer codes that denote groups/programs are categorical even though UCI
# stores them as numbers. Sensitive attributes from the approved design and all
# second-semester features are intentionally absent from these groups.
NUMERICAL_FEATURES = (
    "Application order",
    "Previous qualification (grade)",
    "Admission grade",
    "Curricular units 1st sem (credited)",
    "Curricular units 1st sem (enrolled)",
    "Curricular units 1st sem (evaluations)",
    "Curricular units 1st sem (approved)",
    "Curricular units 1st sem (grade)",
    "Curricular units 1st sem (without evaluations)",
    "Unemployment rate",
    "Inflation rate",
    "GDP",
)

CATEGORICAL_FEATURES = (
    "Application mode",
    "Course",
    "Previous qualification",
    "Mother's qualification",
    "Father's qualification",
    "Mother's occupation",
    "Father's occupation",
)

BINARY_FEATURES = (
    "Daytime/evening attendance",
    "Displaced",
    "Educational special needs",
    "Debtor",
    "Tuition fees up to date",
    "Scholarship holder",
    "International",
)

FEATURE_COLUMNS = NUMERICAL_FEATURES + CATEGORICAL_FEATURES + BINARY_FEATURES
SENSITIVE_FEATURES = (
    "Gender",
    "Nacionality",
    "Marital status",
    "Age at enrollment",
)
SECOND_SEMESTER_FEATURES = (
    "Curricular units 2nd sem (credited)",
    "Curricular units 2nd sem (enrolled)",
    "Curricular units 2nd sem (evaluations)",
    "Curricular units 2nd sem (approved)",
    "Curricular units 2nd sem (grade)",
    "Curricular units 2nd sem (without evaluations)",
)
FORBIDDEN_COLUMNS = frozenset(
    {
        TARGET_COLUMN,
        "outcome",
        "predicted_outcome",
        "override_outcome",
        "student_id",
        "student_name",
        "synthetic_name",
        "id",
        "database_id",
        "student_db_id",
        "record_id",
        *SENSITIVE_FEATURES,
        *SECOND_SEMESTER_FEATURES,
    }
)


class PreprocessingError(ValueError):
    """Raised when dataset or inference features do not match the ML schema."""


@dataclass(frozen=True)
class DatasetSplits:
    """Stratified train, validation, and test partitions in source row order."""

    X_train: pd.DataFrame
    X_validation: pd.DataFrame
    X_test: pd.DataFrame
    y_train: pd.Series
    y_validation: pd.Series
    y_test: pd.Series


def _canonicalize_feature_headers(data: pd.DataFrame) -> pd.DataFrame:
    """Match UCI header capitalization to this module's canonical feature names."""
    canonical = {name.casefold(): name for name in FEATURE_COLUMNS + SENSITIVE_FEATURES}
    canonical.update({name.casefold(): name for name in SECOND_SEMESTER_FEATURES})
    canonical[TARGET_COLUMN.casefold()] = TARGET_COLUMN
    canonical.update({name.casefold(): name for name in FORBIDDEN_COLUMNS})
    rename = {
        original: canonical.get(str(original).strip().casefold(), str(original).strip())
        for original in data.columns
    }
    renamed = data.rename(columns=rename)
    duplicates = renamed.columns[renamed.columns.duplicated()].tolist()
    if duplicates:
        raise PreprocessingError(f"Duplicate columns after header normalization: {duplicates}.")
    return renamed


def validate_target(target: pd.Series) -> pd.Series:
    """Return clean target labels or raise a clear schema error."""
    if not isinstance(target, pd.Series):
        raise PreprocessingError("Target must be a pandas Series.")
    if target.empty:
        raise PreprocessingError("Target contains no rows.")
    if target.isna().any():
        raise PreprocessingError("Target contains missing values.")
    labels = target.astype(str)
    unexpected = sorted(set(labels.unique()) - EXPECTED_OUTCOMES)
    if unexpected:
        raise PreprocessingError(
            f"Unexpected Target values: {unexpected}; expected {sorted(EXPECTED_OUTCOMES)}."
        )
    return labels.rename(TARGET_COLUMN)


def validate_feature_frame(data: pd.DataFrame) -> pd.DataFrame:
    """Select the explicit feature allowlist and validate values and types.

    Extra columns are discarded, including labels, IDs, sensitive attributes,
    and post-landmark second-semester data. Every model feature is required,
    though individual values may be missing and are imputed by the pipeline.
    """
    if not isinstance(data, pd.DataFrame):
        raise PreprocessingError("Features must be provided as a pandas DataFrame.")
    if data.empty:
        raise PreprocessingError("Features contain no rows.")
    frame = _canonicalize_feature_headers(data)
    missing = [column for column in FEATURE_COLUMNS if column not in frame.columns]
    if missing:
        raise PreprocessingError(f"Missing required feature columns: {missing}.")

    selected = frame.loc[:, FEATURE_COLUMNS].copy()
    for column in FEATURE_COLUMNS:
        original = selected[column]
        numeric = pd.to_numeric(original, errors="coerce")
        invalid = original.notna() & numeric.isna()
        if invalid.any():
            examples = original.loc[invalid].astype(str).unique().tolist()[:3]
            raise PreprocessingError(
                f"Feature '{column}' must contain numeric UCI values; found {examples}."
            )
        if numeric.dropna().isin([float("inf"), float("-inf")]).any():
            raise PreprocessingError(f"Feature '{column}' contains a non-finite value.")
        selected[column] = numeric

    for column in BINARY_FEATURES:
        invalid_binary = selected[column].notna() & ~selected[column].isin((0, 1))
        if invalid_binary.any():
            values = sorted(selected.loc[invalid_binary, column].unique().tolist())
            raise PreprocessingError(
                f"Binary feature '{column}' has values {values}; expected 0 or 1."
            )
    return selected


def prepare_dataset(
    data: pd.DataFrame,
    target: pd.Series | None = None,
) -> tuple[pd.DataFrame, pd.Series]:
    """Separate Target from a UCI frame and return validated model features."""
    frame = _canonicalize_feature_headers(data)
    if target is None:
        if TARGET_COLUMN not in frame.columns:
            raise PreprocessingError("Required target column 'Target' is missing.")
        target = frame[TARGET_COLUMN]
    elif TARGET_COLUMN in frame.columns:
        embedded_target = validate_target(frame[TARGET_COLUMN])
        supplied_target = validate_target(target)
        if len(embedded_target) != len(supplied_target) or not embedded_target.reset_index(
            drop=True
        ).equals(supplied_target.reset_index(drop=True)):
            raise PreprocessingError("Supplied Target does not match the frame's Target column.")

    labels = validate_target(target)
    features = validate_feature_frame(frame)
    if len(features) != len(labels):
        raise PreprocessingError(
            f"Feature/Target row count mismatch: {len(features)} != {len(labels)}."
        )
    return features.reset_index(drop=True), labels.reset_index(drop=True)


def load_and_validate_uci_dataset() -> tuple[pd.DataFrame, pd.Series, dict[str, Any]]:
    """Fetch UCI dataset 697 and prepare its allowlisted features and Target."""
    features, target, metadata = load_uci_training_data()
    clean_features, clean_target = prepare_dataset(features, target)
    return clean_features, clean_target, metadata


def build_preprocessor() -> ColumnTransformer:
    """Create train-fittable imputing/encoding transforms with stable ordering."""
    numerical = Pipeline(
        steps=[
            ("imputer", SimpleImputer(strategy="median", keep_empty_features=True)),
            ("scaler", StandardScaler()),
        ]
    )
    categorical = Pipeline(
        steps=[
            ("imputer", SimpleImputer(strategy="most_frequent", keep_empty_features=True)),
            (
                "encoder",
                OneHotEncoder(handle_unknown="ignore", sparse_output=False),
            ),
        ]
    )
    binary = Pipeline(
        steps=[("imputer", SimpleImputer(strategy="most_frequent", keep_empty_features=True))]
    )
    return ColumnTransformer(
        transformers=[
            ("numeric", numerical, list(NUMERICAL_FEATURES)),
            ("categorical", categorical, list(CATEGORICAL_FEATURES)),
            ("binary", binary, list(BINARY_FEATURES)),
        ],
        remainder="drop",
        verbose_feature_names_out=True,
    )


def build_preprocessing_pipeline() -> Pipeline:
    """Return the reusable preprocessing-only pipeline.

    Fit this object on X_train only. The same fitted object can then transform
    validation/test rows and inference data in the identical feature order.
    Training can append an estimator as a later pipeline step.
    """
    return Pipeline(steps=[("preprocessor", build_preprocessor())])


def stratified_split(
    features: pd.DataFrame,
    target: pd.Series,
    *,
    random_state: int = RANDOM_SEED,
) -> DatasetSplits:
    """Split into 70% train, 15% validation, and 15% test, stratified by Target."""
    clean_features = validate_feature_frame(features).reset_index(drop=True)
    clean_target = validate_target(target).reset_index(drop=True)
    if len(clean_features) != len(clean_target):
        raise PreprocessingError(
            f"Feature/Target row count mismatch: {len(clean_features)} != {len(clean_target)}."
        )
    if clean_target.value_counts().min() < 6:
        raise PreprocessingError(
            "Each target class needs at least six rows for stratified train/validation/test splits."
        )

    X_train, X_holdout, y_train, y_holdout = train_test_split(
        clean_features,
        clean_target,
        test_size=0.30,
        stratify=clean_target,
        random_state=random_state,
    )
    X_validation, X_test, y_validation, y_test = train_test_split(
        X_holdout,
        y_holdout,
        test_size=0.50,
        stratify=y_holdout,
        random_state=random_state,
    )
    return DatasetSplits(
        X_train=X_train.reset_index(drop=True),
        X_validation=X_validation.reset_index(drop=True),
        X_test=X_test.reset_index(drop=True),
        y_train=y_train.reset_index(drop=True),
        y_validation=y_validation.reset_index(drop=True),
        y_test=y_test.reset_index(drop=True),
    )
