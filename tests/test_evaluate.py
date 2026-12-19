"""Tests for evaluation metrics and generated reports/visualizations."""

from __future__ import annotations

import json
from pathlib import Path
import xml.etree.ElementTree as ET

import pytest

from src.ml.evaluate import calculate_metrics, write_evaluation_outputs
from src.ml.preprocessing import OUTCOME_ORDER


def _metric_fixture(y_true: list[str], y_predicted: list[str]) -> dict[str, object]:
    metrics = calculate_metrics(y_true, y_predicted)
    metrics["training_time_seconds"] = 0.25
    metrics["prediction_time_seconds"] = 0.01
    metrics["prediction_time_seconds_per_sample"] = 0.01 / len(y_true)
    metrics["training_rows"] = 8
    return metrics


def test_calculate_metrics_uses_fixed_class_order_and_reports_dropout_recall() -> None:
    metrics = calculate_metrics(
        ["Dropout", "Dropout", "Enrolled", "Graduate"],
        ["Dropout", "Enrolled", "Graduate", "Graduate"],
    )

    assert metrics["class_order"] == list(OUTCOME_ORDER)
    assert metrics["accuracy"] == 0.5
    assert metrics["macro_f1"] == pytest.approx(4 / 9)
    assert metrics["weighted_f1"] == 0.5
    assert metrics["confusion_matrix"] == [[1, 1, 0], [0, 0, 1], [0, 0, 1]]
    assert metrics["per_class"]["Dropout"] == {
        "precision": 1.0,
        "recall": 0.5,
        "f1_score": pytest.approx(2 / 3),
        "support": 2,
    }
    assert metrics["dropout_recall"] == 0.5
    assert "macro avg" in metrics["classification_report"]
    assert "weighted avg" in metrics["classification_report"]


def test_calculate_metrics_rejects_invalid_lengths_and_unknown_classes() -> None:
    with pytest.raises(ValueError, match="same non-zero length"):
        calculate_metrics(["Dropout"], [])
    with pytest.raises(ValueError, match="outside the configured class order"):
        calculate_metrics(["Unknown"], ["Dropout"])


def test_write_evaluation_outputs_creates_machine_reports_tables_and_svgs(
    tmp_path: Path,
) -> None:
    logistic = _metric_fixture(
        ["Dropout", "Dropout", "Enrolled", "Graduate"],
        ["Dropout", "Enrolled", "Enrolled", "Graduate"],
    )
    forest = _metric_fixture(
        ["Dropout", "Dropout", "Enrolled", "Graduate"],
        ["Dropout", "Dropout", "Enrolled", "Graduate"],
    )
    results = {
        "model_version_id": "synthetic-test-version",
        "class_order": list(OUTCOME_ORDER),
        "selected_model": "RandomForestClassifier",
        "split_class_distributions": {
            "train": {"Dropout": 40, "Enrolled": 20, "Graduate": 40},
            "validation": {"Dropout": 9, "Enrolled": 5, "Graduate": 9},
            "test": {"Dropout": 9, "Enrolled": 5, "Graduate": 9},
        },
        "validation_candidates": {
            "logistic_regression": logistic,
            "random_forest": forest,
        },
        "final_test_selected_model": forest,
    }

    files = write_evaluation_outputs(results, tmp_path)

    expected = {
        "evaluation_results.json",
        "model_comparison.csv",
        "classification_report_logistic_regression.json",
        "classification_report_random_forest.json",
        "classification_report_final_test_selected.json",
        "confusion_matrix_logistic_regression_validation.svg",
        "confusion_matrix_random_forest_validation.svg",
        "confusion_matrix_final_test_selected.svg",
        "class_distribution.svg",
        "model_comparison.svg",
    }
    assert expected.issubset(set(files))
    saved = json.loads((tmp_path / "evaluation_results.json").read_text(encoding="utf-8"))
    assert saved["validation_candidates"]["random_forest"]["dropout_recall"] == forest[
        "dropout_recall"
    ]
    assert set(expected).issubset(set(saved["output_files"]))
    assert len(saved["output_files"]) == len(set(saved["output_files"]))
    assert (tmp_path / "model_comparison.csv").read_text(encoding="utf-8").startswith("model,")
    for filename in expected:
        if filename.endswith(".svg"):
            ET.parse(tmp_path / filename)
