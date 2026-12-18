"""Tests for dataset validation, identities, and transactional SQLite import."""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
import pytest

from src.db.database import get_connection, initialize_database
from src.api.main import get_student
from src.scripts import load_dataset


def make_dataset(*targets: str) -> pd.DataFrame:
    """Build small valid UCI-shaped dataframes without using the live dataset."""
    rows = []
    for index, target in enumerate(targets):
        row = {column: 1 for column in load_dataset.EXPECTED_FEATURE_COLUMNS}
        for column in load_dataset.CONTINUOUS_COLUMNS:
            row[column] = 1.5
        row["Course"] = 171
        row["Application order"] = index + 1
        row["Target"] = target
        rows.append(row)
    return pd.DataFrame(rows, columns=load_dataset.REQUIRED_COLUMNS)


@pytest.fixture
def temporary_database(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Point the production database connector at an isolated temporary SQLite file."""
    database_path = tmp_path / "loader-test.sqlite"
    monkeypatch.setenv("APP_DB_PATH", str(database_path))
    initialize_database()
    return database_path


@pytest.mark.parametrize("delimiter", [",", ";"])
def test_detect_delimiter_and_load_csv(tmp_path: Path, delimiter: str) -> None:
    data = make_dataset("Dropout")
    path = tmp_path / "students.csv"
    data.to_csv(path, index=False, sep=delimiter)

    assert load_dataset.detect_delimiter(path) == delimiter
    loaded = load_dataset.load_csv(path)
    assert loaded.shape == (1, 37)


def test_load_csv_reports_missing_empty_bad_encoding_and_malformed_files(tmp_path: Path) -> None:
    missing_path = tmp_path / "missing.csv"
    with pytest.raises(load_dataset.DatasetValidationError, match="not found"):
        load_dataset.load_csv(missing_path)

    empty_path = tmp_path / "empty.csv"
    empty_path.write_bytes(b"")
    with pytest.raises(load_dataset.DatasetValidationError, match="empty"):
        load_dataset.load_csv(empty_path)

    invalid_encoding_path = tmp_path / "invalid-encoding.csv"
    invalid_encoding_path.write_bytes(b"a,b\n\xff,2\n")
    with pytest.raises(load_dataset.DatasetValidationError, match="Could not read dataset CSV"):
        load_dataset.load_csv(invalid_encoding_path)

    malformed_path = tmp_path / "malformed.csv"
    malformed_header = ",".join(load_dataset.REQUIRED_COLUMNS)
    malformed_row = ",".join(["1"] * (len(load_dataset.REQUIRED_COLUMNS) + 1))
    malformed_path.write_text(f"{malformed_header}\n{malformed_row}\n", encoding="utf-8")
    with pytest.raises(load_dataset.DatasetValidationError, match="Malformed CSV"):
        load_dataset.load_csv(malformed_path)


def test_load_csv_wraps_delimiter_read_errors(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    path = tmp_path / "unreadable.csv"
    path.write_text("a,b\n1,2\n", encoding="utf-8")

    def raise_permission_error(_: Path) -> str:
        raise PermissionError("access denied")

    monkeypatch.setattr(load_dataset, "detect_delimiter", raise_permission_error)
    with pytest.raises(load_dataset.DatasetValidationError, match="Could not read dataset CSV.*access denied"):
        load_dataset.load_csv(path)


def test_validate_rejects_empty_missing_columns_missing_target_and_unknown_target() -> None:
    empty = make_dataset().iloc[0:0]
    _, empty_report = load_dataset.validate_dataset(empty)
    assert any("no records" in issue for issue in empty_report.issues)

    no_feature = make_dataset("Graduate").drop(columns=["Course"])
    _, feature_report = load_dataset.validate_dataset(no_feature)
    assert any("Course" in issue for issue in feature_report.issues)

    no_target = make_dataset("Graduate").drop(columns=["Target"])
    _, target_report = load_dataset.validate_dataset(no_target)
    assert any("target variable 'Target' is missing" in issue for issue in target_report.issues)

    invalid_target = make_dataset("Unknown")
    _, invalid_report = load_dataset.validate_dataset(invalid_target)
    assert any("Unexpected Target values" in issue for issue in invalid_report.issues)


def test_validate_reports_missing_values_types_duplicates_and_numeric_ranges() -> None:
    data = make_dataset("Dropout", "Graduate")
    data.loc[1, "Course"] = None
    data["Application mode"] = data["Application mode"].astype(object)
    data.loc[0, "Application mode"] = "wrong-type"
    data.loc[1, "Target"] = "Invalid"
    duplicate = pd.concat([make_dataset("Enrolled"), make_dataset("Enrolled")], ignore_index=True)

    _, report = load_dataset.validate_dataset(data)
    assert report.missing_values == 1
    assert any("unexpected dtype" in issue for issue in report.issues)
    assert any("Unexpected Target values" in issue for issue in report.issues)

    _, duplicate_report = load_dataset.validate_dataset(duplicate)
    assert duplicate_report.duplicate_records == 1
    assert any("duplicate source records" in issue for issue in duplicate_report.issues)

    bad_integer = make_dataset("Graduate")
    bad_integer["Application mode"] = bad_integer["Application mode"].astype(float)
    bad_integer.loc[0, "Application mode"] = 1.5
    _, integer_report = load_dataset.validate_dataset(bad_integer)
    assert any("non-integer value" in issue for issue in integer_report.issues)


def test_synthetic_identities_are_unique_deterministic_and_do_not_modify_source() -> None:
    source = make_dataset("Dropout", "Enrolled", "Graduate")
    original = source.copy(deep=True)

    first = load_dataset.add_synthetic_identities(source)
    second = load_dataset.add_synthetic_identities(source)

    assert first["student_id"].tolist() == ["STU0001", "STU0002", "STU0003"]
    assert first["student_name"].tolist() == ["Student 0001", "Student 0002", "Student 0003"]
    assert first["student_id"].is_unique
    assert first["student_name"].is_unique
    pd.testing.assert_frame_equal(first, second)
    pd.testing.assert_frame_equal(source, original)


def test_import_maps_all_features_and_repeat_import_is_idempotent(temporary_database: Path) -> None:
    source = make_dataset("Dropout", "Graduate", "Enrolled")
    validated, report = load_dataset.validate_dataset(source)

    assert load_dataset.import_dataset(validated, report) == 3
    assert load_dataset.import_dataset(validated, report) == 0

    connection = get_connection()
    try:
        assert connection.execute("SELECT COUNT(*) FROM students").fetchone()[0] == 3
        rows = connection.execute(
            "SELECT student_id, synthetic_name, outcome, features_json FROM students ORDER BY student_id"
        ).fetchall()
        assert rows[0]["student_id"] == "STU0001"
        assert rows[0]["synthetic_name"] == "Student 0001"
        assert rows[0]["outcome"] == "Dropout"
        assert set(json.loads(rows[0]["features_json"])) == set(load_dataset.EXPECTED_FEATURE_COLUMNS)
        profile = get_student("STU0001", {}, connection)
        assert profile.student_id == "STU0001"
        assert profile.synthetic_name == "Student 0001"
        assert profile.outcome == "Dropout"
        assert set(profile.features) == set(load_dataset.EXPECTED_FEATURE_COLUMNS)
    finally:
        connection.close()


def test_matching_legacy_record_is_skipped_by_content(temporary_database: Path) -> None:
    source = make_dataset("Dropout", "Graduate")
    validated, report = load_dataset.validate_dataset(source)
    legacy_features = {
        column: value.item() if hasattr(value, "item") else value
        for column, value in validated.iloc[0].drop(labels=["Target"]).items()
    }
    connection = get_connection()
    try:
        connection.execute(
            """INSERT INTO students
               (student_id, synthetic_name, course, outcome, features_json)
               VALUES (?, ?, ?, ?, ?)""",
            ("S0001", "Legacy Demo", "171", "Dropout", json.dumps(legacy_features)),
        )
        connection.commit()
    finally:
        connection.close()

    assert load_dataset.import_dataset(validated, report) == 1
    connection = get_connection()
    try:
        assert connection.execute("SELECT COUNT(*) FROM students").fetchone()[0] == 2
    finally:
        connection.close()


def test_conflicting_deterministic_id_rolls_back_prior_inserts(temporary_database: Path) -> None:
    source = make_dataset("Dropout", "Graduate")
    validated, report = load_dataset.validate_dataset(source)
    connection = get_connection()
    try:
        connection.execute(
            """INSERT INTO students
               (student_id, synthetic_name, course, outcome, features_json)
               VALUES (?, ?, ?, ?, ?)""",
            ("STU0002", "Unrelated Student", "999", "Enrolled", "{}"),
        )
        connection.commit()
    finally:
        connection.close()

    with pytest.raises(load_dataset.DatasetValidationError, match="Student ID conflict.*STU0002"):
        load_dataset.import_dataset(validated, report)

    connection = get_connection()
    try:
        rows = connection.execute("SELECT student_id FROM students").fetchall()
        assert [row["student_id"] for row in rows] == ["STU0002"]
    finally:
        connection.close()


def test_unexpected_sqlite_constraint_rolls_back_with_clear_error(temporary_database: Path) -> None:
    source = make_dataset("Dropout", "Graduate")
    validated, report = load_dataset.validate_dataset(source)
    connection = get_connection()
    try:
        connection.execute(
            """CREATE TRIGGER reject_second_student BEFORE INSERT ON students
               WHEN NEW.student_id = 'STU0002'
               BEGIN SELECT RAISE(ABORT, 'simulated unrelated constraint'); END;"""
        )
        connection.commit()
    finally:
        connection.close()

    with pytest.raises(
        load_dataset.DatasetValidationError,
        match="unexpected constraint.*transaction rolled back.*simulated unrelated constraint",
    ):
        load_dataset.import_dataset(validated, report)

    connection = get_connection()
    try:
        assert connection.execute("SELECT COUNT(*) FROM students").fetchone()[0] == 0
    finally:
        connection.close()


def test_import_summary_percentages_and_empty_dataset(capsys: pytest.CaptureFixture[str]) -> None:
    source = make_dataset("Dropout", "Graduate", "Graduate", "Enrolled")
    _, report = load_dataset.validate_dataset(source)
    load_dataset.print_import_summary(report, imported_records=4)
    output = capsys.readouterr().out
    assert "Dropout: 1 (25.00%)" in output
    assert "Graduate: 2 (50.00%)" in output
    assert "Enrolled: 1 (25.00%)" in output

    _, empty_report = load_dataset.validate_dataset(make_dataset().iloc[0:0])
    load_dataset.print_import_summary(empty_report, imported_records=0)
    empty_output = capsys.readouterr().out
    assert "Dropout: 0 (0.00%)" in empty_output
