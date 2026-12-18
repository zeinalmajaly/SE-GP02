"""Validate a UCI student CSV and import it into the local SQLite database."""

from __future__ import annotations

import argparse
import csv
import json
import math
import sqlite3
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pandas as pd

from src.db.database import get_connection, initialize_database


PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DATASET = PROJECT_ROOT / "data" / "raw" / "data.csv"
TARGET_COLUMN = "Target"
EXPECTED_TARGETS = {"Dropout", "Enrolled", "Graduate"}
EXPECTED_FEATURE_COLUMNS = (
    "Marital status", "Application mode", "Application order", "Course",
    "Daytime/evening attendance", "Previous qualification",
    "Previous qualification (grade)", "Nacionality", "Mother's qualification",
    "Father's qualification", "Mother's occupation", "Father's occupation",
    "Admission grade", "Displaced", "Educational special needs", "Debtor",
    "Tuition fees up to date", "Gender", "Scholarship holder", "Age at enrollment",
    "International", "Curricular units 1st sem (credited)",
    "Curricular units 1st sem (enrolled)", "Curricular units 1st sem (evaluations)",
    "Curricular units 1st sem (approved)", "Curricular units 1st sem (grade)",
    "Curricular units 1st sem (without evaluations)",
    "Curricular units 2nd sem (credited)", "Curricular units 2nd sem (enrolled)",
    "Curricular units 2nd sem (evaluations)", "Curricular units 2nd sem (approved)",
    "Curricular units 2nd sem (grade)",
    "Curricular units 2nd sem (without evaluations)", "Unemployment rate",
    "Inflation rate", "GDP",
)
REQUIRED_COLUMNS = (*EXPECTED_FEATURE_COLUMNS, TARGET_COLUMN)
CONTINUOUS_COLUMNS = {
    "Previous qualification (grade)", "Admission grade",
    "Curricular units 1st sem (grade)", "Curricular units 2nd sem (grade)",
    "Unemployment rate", "Inflation rate", "GDP",
}
INTEGER_COLUMNS = set(EXPECTED_FEATURE_COLUMNS) - CONTINUOUS_COLUMNS
BINARY_COLUMNS = {
    "Daytime/evening attendance", "Displaced", "Educational special needs",
    "Debtor", "Tuition fees up to date", "Gender", "Scholarship holder", "International",
}


@dataclass(frozen=True)
class DatasetReport:
    """Validation facts needed for import diagnostics and the final summary."""

    source_records: int
    missing_values: int
    duplicate_records: int
    target_counts: dict[str, int]
    issues: tuple[str, ...]


class DatasetValidationError(ValueError):
    """Raised when the input CSV cannot be imported without hiding data issues."""


def detect_delimiter(csv_path: Path) -> str:
    """Detect the CSV delimiter from the file instead of assuming comma-separated data."""
    with csv_path.open("r", encoding="utf-8-sig", newline="") as dataset_file:
        sample = dataset_file.read(8192)
    try:
        return csv.Sniffer().sniff(sample, delimiters=",;\t|").delimiter
    except csv.Error:
        # A short or malformed sample may be too uniform for Sniffer; infer from
        # the header's actual separator counts rather than assuming a delimiter.
        header = next((line for line in sample.splitlines() if line.strip()), "")
        counts = {delimiter: header.count(delimiter) for delimiter in ",;\t|"}
        delimiter, occurrences = max(counts.items(), key=lambda item: item[1])
        if occurrences:
            return delimiter
        raise DatasetValidationError(
            "Could not detect the CSV delimiter. Expected comma, semicolon, tab, or pipe separated data."
        ) from None


def _validate_csv_structure(csv_path: Path, delimiter: str) -> None:
    """Reject malformed quoting and rows whose field counts differ from the header."""
    with csv_path.open("r", encoding="utf-8-sig", newline="") as dataset_file:
        reader = csv.reader(dataset_file, delimiter=delimiter, strict=True)
        try:
            header = next(reader)
            expected_fields = len(header)
            for row_number, row in enumerate(reader, start=2):
                if len(row) != expected_fields:
                    raise DatasetValidationError(
                        f"Malformed CSV at line {row_number}: expected {expected_fields} fields, "
                        f"found {len(row)}."
                    )
        except StopIteration:
            raise DatasetValidationError(f"Dataset file is empty: {csv_path}") from None


def load_csv(csv_path: Path) -> pd.DataFrame:
    """Load the dataset with pandas using a detected delimiter and original values."""
    try:
        if not csv_path.is_file():
            raise DatasetValidationError(
                f"Dataset file was not found: {csv_path}\n"
                "Place the UCI data.csv file under data/ or pass its location with --input."
            )
        if csv_path.stat().st_size == 0:
            raise DatasetValidationError(f"Dataset file is empty: {csv_path}")
        delimiter = detect_delimiter(csv_path)
        _validate_csv_structure(csv_path, delimiter)
        return pd.read_csv(
            csv_path, sep=delimiter, encoding="utf-8-sig", on_bad_lines="error"
        )
    except DatasetValidationError:
        raise
    except (csv.Error, pd.errors.ParserError, pd.errors.EmptyDataError,
            UnicodeDecodeError, OSError) as error:
        raise DatasetValidationError(f"Could not read dataset CSV '{csv_path}': {error}") from error


def _canonicalize_headers(data: pd.DataFrame) -> pd.DataFrame:
    """Match UCI headers case-insensitively while retaining all source values."""
    expected_by_casefold = {name.casefold(): name for name in REQUIRED_COLUMNS}
    renamed = {
        original: expected_by_casefold.get(str(original).strip().casefold(), str(original).strip())
        for original in data.columns
    }
    return data.rename(columns=renamed)


def validate_dataset(data: pd.DataFrame) -> tuple[pd.DataFrame, DatasetReport]:
    """Validate schema, target, types, missing cells, and repeated source records."""
    dataset = _canonicalize_headers(data)
    issues: list[str] = []
    source_records = len(dataset.index)

    if dataset.empty:
        issues.append("Dataset contains no records.")

    duplicate_headers = dataset.columns[dataset.columns.duplicated()].tolist()
    if duplicate_headers:
        issues.append(f"Dataset contains duplicate column names: {duplicate_headers}.")

    missing_columns = [name for name in REQUIRED_COLUMNS if name not in dataset.columns]
    if TARGET_COLUMN in missing_columns:
        issues.append("Required target variable 'Target' is missing.")
    other_missing_columns = [name for name in missing_columns if name != TARGET_COLUMN]
    if other_missing_columns:
        issues.append(f"Missing required feature columns: {other_missing_columns}.")

    missing_values = int(dataset.isna().sum().sum())
    if missing_values:
        by_column = dataset.isna().sum()
        details = {name: int(count) for name, count in by_column.items() if count}
        issues.append(f"Found {missing_values} missing values: {details}.")

    duplicate_records = int(dataset.duplicated().sum()) if not dataset.empty else 0
    if duplicate_records:
        issues.append(f"Found {duplicate_records} duplicate source records.")

    target_counts: dict[str, int] = {}
    if TARGET_COLUMN in dataset.columns:
        target_values = dataset[TARGET_COLUMN]
        target_counts = {
            str(value): int(count)
            for value, count in target_values.value_counts(dropna=False).items()
        }
        unexpected_targets = sorted(
            str(value) for value in target_values.dropna().unique()
            if value not in EXPECTED_TARGETS
        )
        if unexpected_targets:
            issues.append(
                f"Unexpected Target values: {unexpected_targets}; "
                f"expected {sorted(EXPECTED_TARGETS)}."
            )
        if target_values.isna().any():
            issues.append("Target contains missing values.")

    if not dataset.empty:
        for column in EXPECTED_FEATURE_COLUMNS:
            if column not in dataset.columns:
                continue
            if not pd.api.types.is_numeric_dtype(dataset[column]):
                issues.append(
                    f"Feature '{column}' has unexpected dtype {dataset[column].dtype}; "
                    "expected a numeric UCI feature."
                )
                continue
            if dataset[column].isna().any():
                continue
            if not dataset[column].map(math.isfinite).all():
                issues.append(f"Feature '{column}' contains a non-finite numeric value.")
            if column in INTEGER_COLUMNS and not dataset[column].map(
                lambda value: float(value).is_integer()
            ).all():
                issues.append(f"Feature '{column}' contains a non-integer value.")
            if column in BINARY_COLUMNS and not dataset[column].isin({0, 1}).all():
                unexpected_values = sorted(dataset.loc[~dataset[column].isin({0, 1}), column].unique().tolist())
                issues.append(f"Feature '{column}' has unexpected values: {unexpected_values}; expected 0 or 1.")
        if "Application order" in dataset.columns:
            if not dataset["Application order"].between(0, 9).all():
                issues.append("Feature 'Application order' contains values outside the documented range 0 to 9.")
        for grade_column in ("Previous qualification (grade)", "Admission grade"):
            if grade_column in dataset.columns and not dataset[grade_column].between(0, 200).all():
                issues.append(f"Feature '{grade_column}' contains values outside the documented range 0 to 200.")
        for grade_column in ("Curricular units 1st sem (grade)", "Curricular units 2nd sem (grade)"):
            if grade_column in dataset.columns and not dataset[grade_column].between(0, 20).all():
                issues.append(f"Feature '{grade_column}' contains values outside the expected range 0 to 20.")
        for count_column in EXPECTED_FEATURE_COLUMNS:
            if "Curricular units" in count_column and "grade" not in count_column:
                if count_column in dataset.columns and (dataset[count_column] < 0).any():
                    issues.append(f"Count feature '{count_column}' contains negative values.")
        if TARGET_COLUMN in dataset.columns and not (
            pd.api.types.is_object_dtype(dataset[TARGET_COLUMN].dtype)
            or pd.api.types.is_string_dtype(dataset[TARGET_COLUMN].dtype)
            or isinstance(dataset[TARGET_COLUMN].dtype, pd.CategoricalDtype)
        ):
            issues.append(
                f"Target has unexpected dtype {dataset[TARGET_COLUMN].dtype}; expected text labels."
            )

    report = DatasetReport(
        source_records=source_records,
        missing_values=missing_values,
        duplicate_records=duplicate_records,
        target_counts=target_counts,
        issues=tuple(issues),
    )
    return dataset, report


def add_synthetic_identities(data: pd.DataFrame) -> pd.DataFrame:
    """Return a copy with deterministic, unique demo IDs and fictional names."""
    dataset = data.copy()
    dataset.insert(0, "student_id", [f"STU{number:04d}" for number in range(1, len(dataset) + 1)])
    dataset.insert(1, "student_name", [f"Student {number:04d}" for number in range(1, len(dataset) + 1)])
    return dataset


def _python_value(value: Any) -> Any:
    """Convert pandas scalar values to standard Python values for JSON encoding."""
    return value.item() if hasattr(value, "item") else value


def _student_insert_values(row: dict[str, Any]) -> tuple[str, str, str, str, str]:
    """Map one source row to the existing students table, retaining every feature."""
    features = {
        column: _python_value(row[column])
        for column in EXPECTED_FEATURE_COLUMNS
    }
    return (
        row["student_id"],
        row["student_name"],
        str(_python_value(row["Course"])),
        str(row[TARGET_COLUMN]),
        json.dumps(features, ensure_ascii=False, separators=(",", ":")),
    )


def _record_signature(outcome: str, features: dict[str, Any]) -> tuple[str, tuple[tuple[str, float], ...]]:
    """Build a stable content key that treats equivalent int/float values alike."""
    normalized_features = tuple(
        sorted((str(column).strip().casefold(), float(value)) for column, value in features.items())
    )
    return outcome, normalized_features


def import_dataset(data: pd.DataFrame, report: DatasetReport) -> int:
    """Import validated data atomically, skipping prior imports by ID or row content."""
    if report.issues:
        raise DatasetValidationError("Dataset validation failed:\n- " + "\n- ".join(report.issues))

    identified_data = add_synthetic_identities(data)
    initialize_database()
    connection = get_connection()
    before_changes = connection.total_changes
    try:
        connection.execute("BEGIN IMMEDIATE")
        existing_signatures: set[tuple[str, tuple[tuple[str, float], ...]]] = set()
        existing_student_ids: dict[
            str, tuple[str, tuple[tuple[str, float], ...]] | None
        ] = {}
        for existing in connection.execute(
            "SELECT student_id, outcome, features_json FROM students"
        ):
            existing_student_ids[existing["student_id"]] = None
            try:
                existing_features = json.loads(existing["features_json"])
                if existing["outcome"] and isinstance(existing_features, dict):
                    signature = _record_signature(existing["outcome"], existing_features)
                    existing_signatures.add(signature)
                    existing_student_ids[existing["student_id"]] = signature
            except (TypeError, ValueError):
                # Other application records may not have a comparable feature payload.
                continue

        for row in identified_data.to_dict(orient="records"):
            source_features = {column: row[column] for column in EXPECTED_FEATURE_COLUMNS}
            signature = _record_signature(str(row[TARGET_COLUMN]), source_features)
            if row["student_id"] in existing_student_ids:
                if existing_student_ids[row["student_id"]] == signature:
                    continue
                raise DatasetValidationError(
                    f"Student ID conflict for {row['student_id']}: that ID is already assigned "
                    "to a different record. No records from this import were committed."
                )
            if signature in existing_signatures:
                continue
            cursor = connection.execute(
                """INSERT INTO students
                   (student_id, synthetic_name, course, outcome, features_json)
                   VALUES (?, ?, ?, ?, ?)""",
                _student_insert_values(row),
            )
            if cursor.rowcount:
                existing_signatures.add(signature)
                existing_student_ids[row["student_id"]] = signature
        imported_records = connection.total_changes - before_changes
        connection.commit()
        return imported_records
    except DatasetValidationError:
        connection.rollback()
        raise
    except (sqlite3.Error, TypeError, ValueError) as error:
        connection.rollback()
        raise DatasetValidationError(
            f"SQLite import failed due to an unexpected constraint or data error; "
            f"transaction rolled back: {error}"
        ) from error
    finally:
        connection.close()


def print_import_summary(report: DatasetReport, imported_records: int) -> None:
    """Print source quality checks, import counts, and the target distribution."""
    skipped_records = report.source_records - imported_records
    print("Dataset import completed.")
    print(f"Source records: {report.source_records}")
    print(f"Imported records: {imported_records}")
    print(f"Skipped records (already imported): {skipped_records}")
    print(f"Missing values: {report.missing_values}")
    print(f"Duplicate source records: {report.duplicate_records}")
    print("Target class distribution:")
    for target in sorted(EXPECTED_TARGETS):
        count = report.target_counts.get(target, 0)
        percentage = (count / report.source_records * 100) if report.source_records else 0.0
        print(f"  {target}: {count} ({percentage:.2f}%)")


def main() -> int:
    """Parse command-line options and run the complete validation/import flow."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--input", type=Path, default=DEFAULT_DATASET,
        help=f"CSV path (default: {DEFAULT_DATASET})",
    )
    args = parser.parse_args()

    try:
        source_data = load_csv(args.input)
        validated_data, report = validate_dataset(source_data)
        imported_records = import_dataset(validated_data, report)
    except DatasetValidationError as error:
        print(f"Dataset import failed: {error}", file=sys.stderr)
        return 1

    print_import_summary(report, imported_records)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
