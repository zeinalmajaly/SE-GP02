"""Unit tests for UCI feature validation and preprocessing behavior."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from src.ml import preprocessing


@pytest.fixture
def synthetic_uci_frame() -> pd.DataFrame:
    """Return 100 deterministic UCI-shaped rows with balanced outcome labels."""
    rows: list[dict[str, object]] = []
    outcomes = ["Dropout", "Enrolled", "Graduate"]
    for index in range(100):
        row: dict[str, object] = {
            feature: float(index % 8 + 1) for feature in preprocessing.NUMERICAL_FEATURES
        }
        row.update(
            {
                feature: index % 3 + 1
                for feature in preprocessing.CATEGORICAL_FEATURES
            }
        )
        row.update({feature: index % 2 for feature in preprocessing.BINARY_FEATURES})
        row.update(
            {
                "Gender": index % 2,
                "Nacionality": index % 4,
                "Marital status": index % 3,
                "Age at enrollment": 18 + index % 20,
                "Curricular units 2nd sem (approved)": index % 7,
                "student_id": f"STU{index:04d}",
                "synthetic_name": f"Student {index:04d}",
                "database_id": index + 1,
                "outcome": outcomes[index % 3],
                "Target": outcomes[index % 3],
            }
        )
        rows.append(row)
    frame = pd.DataFrame(rows)
    frame.loc[0, "GDP"] = np.nan
    frame.loc[1, "Course"] = np.nan
    frame.loc[2, "Debtor"] = np.nan
    return frame


def test_feature_selection_excludes_target_sensitive_and_post_landmark_data(
    synthetic_uci_frame: pd.DataFrame,
) -> None:
    features, target = preprocessing.prepare_dataset(synthetic_uci_frame)

    assert tuple(features.columns) == preprocessing.FEATURE_COLUMNS
    assert "Target" not in features.columns
    assert "outcome" not in features.columns
    assert "student_id" not in features.columns
    assert "database_id" not in features.columns
    assert set(preprocessing.SENSITIVE_FEATURES).isdisjoint(features.columns)
    assert set(preprocessing.SECOND_SEMESTER_FEATURES).isdisjoint(features.columns)
    assert len(target) == len(features) == 100


def test_missing_features_are_imputed_by_fitted_pipeline(
    synthetic_uci_frame: pd.DataFrame,
) -> None:
    features, target = preprocessing.prepare_dataset(synthetic_uci_frame)
    splits = preprocessing.stratified_split(features, target)
    pipeline = preprocessing.build_preprocessing_pipeline().fit(splits.X_train)

    transformed = pipeline.transform(features)

    assert np.isfinite(transformed).all()
    assert transformed.shape[0] == len(features)


def test_categorical_codes_are_encoded_and_unseen_categories_are_ignored(
    synthetic_uci_frame: pd.DataFrame,
) -> None:
    features, target = preprocessing.prepare_dataset(synthetic_uci_frame)
    splits = preprocessing.stratified_split(features, target)
    pipeline = preprocessing.build_preprocessing_pipeline().fit(splits.X_train)
    inference = splits.X_test.copy()
    inference.loc[0, "Course"] = 999999

    transformed = pipeline.transform(inference)

    assert transformed.shape[0] == len(inference)
    assert transformed.shape[1] == len(pipeline.get_feature_names_out())
    assert np.isfinite(transformed).all()
    course_features = [
        name for name in pipeline.get_feature_names_out() if name.startswith("categorical__Course_")
    ]
    assert len(course_features) > 0


def test_missing_required_feature_has_clear_error(synthetic_uci_frame: pd.DataFrame) -> None:
    incomplete = synthetic_uci_frame.drop(columns=["GDP"])

    with pytest.raises(preprocessing.PreprocessingError, match="GDP"):
        preprocessing.prepare_dataset(incomplete)


def test_invalid_numeric_and_binary_values_are_rejected(
    synthetic_uci_frame: pd.DataFrame,
) -> None:
    invalid_numeric = synthetic_uci_frame.copy()
    invalid_numeric["Admission grade"] = invalid_numeric["Admission grade"].astype(object)
    invalid_numeric.loc[0, "Admission grade"] = "not-a-grade"
    invalid_binary = synthetic_uci_frame.copy()
    invalid_binary.loc[0, "Debtor"] = 2

    with pytest.raises(preprocessing.PreprocessingError, match="Admission grade"):
        preprocessing.prepare_dataset(invalid_numeric)
    with pytest.raises(preprocessing.PreprocessingError, match="Debtor"):
        preprocessing.prepare_dataset(invalid_binary)


def test_stratified_split_is_reproducible_and_70_15_15(
    synthetic_uci_frame: pd.DataFrame,
) -> None:
    features, target = preprocessing.prepare_dataset(synthetic_uci_frame)

    first = preprocessing.stratified_split(features, target)
    second = preprocessing.stratified_split(features, target)

    assert (len(first.X_train), len(first.X_validation), len(first.X_test)) == (70, 15, 15)
    pd.testing.assert_frame_equal(first.X_train, second.X_train)
    pd.testing.assert_series_equal(first.y_validation, second.y_validation)
    for partition in (first.y_train, first.y_validation, first.y_test):
        assert set(partition.unique()) == set(preprocessing.OUTCOME_ORDER)


def test_uci_loader_is_wrapped_by_schema_validation(
    synthetic_uci_frame: pd.DataFrame, monkeypatch: pytest.MonkeyPatch
) -> None:
    source_features = synthetic_uci_frame.drop(columns="Target")
    source_target = synthetic_uci_frame["Target"]
    metadata = {"uci_id": 697}
    monkeypatch.setattr(
        preprocessing,
        "load_uci_training_data",
        lambda: (source_features, source_target, metadata),
    )

    features, target, returned_metadata = preprocessing.load_and_validate_uci_dataset()

    assert tuple(features.columns) == preprocessing.FEATURE_COLUMNS
    assert "Target" not in features.columns
    assert target.name == "Target"
    assert returned_metadata == metadata
