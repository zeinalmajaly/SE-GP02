# Dataset Description

## 1. Dataset Overview

| Item | Description |
|---|---|
| Dataset | *Predict Students' Dropout and Academic Success* |
| Source | [UCI Machine Learning Repository, dataset 697](https://archive.ics.uci.edu/dataset/697/predict+students+dropout+and+academic+success) |
| Downloaded file | `data/raw/data.csv` (local, Git-ignored source file) |
| License | Creative Commons Attribution 4.0 International (CC BY 4.0); credit the dataset creators when reusing it. |
| File size in this checkout | 495,642 bytes |
| Observed dimensions | 4,424 records and 37 columns: 36 features and the `Target` column |

The dataset concerns students in higher education. Its records combine enrollment and demographic information with first- and second-semester academic results. UCI describes the task as a three-class classification problem and reports 4,424 instances, 36 features, and no missing values. The dimensions and quality figures below were also checked against the downloaded CSV in this repository. ([UCI dataset page](https://archive.ics.uci.edu/dataset/697/predict+students+dropout+and+academic+success))

**Dataset citation:** Valentim Realinho, M&oacute;nica Vieira Martins, Jorge Machado, and Lu&iacute;s Baptista (2021), *Predict Students' Dropout and Academic Success*, UCI Machine Learning Repository, [doi:10.24432/C5MC89](https://doi.org/10.24432/C5MC89).

**Associated publication listed by UCI:** M&oacute;nica V. Martins, Daniel Tolledo, Jorge Machado, Lu&iacute;s M. T. Baptista, and Valentim Realinho (2021), "Early prediction of student's performance in higher education: a case study," in *Trends and Applications in Information Systems and Technologies*. Bibliographic details are included as listed by UCI; this document does not infer volume or page numbers. ([UCI dataset page](https://archive.ics.uci.edu/dataset/697/predict+students+dropout+and+academic+success))

## 2. Dataset Structure

The downloaded file is comma-delimited. The delimiter was detected from the file rather than assumed. The source headers below retain their spelling and capitalization, including `Marital Status` and `Nacionality`.

Pandas inferred 29 integer columns, 7 floating-point columns, and one object/text column (`Target`). These storage types do not mean every numeric field is a continuous measurement: many integers are codes for categories.

### Demographic and socioeconomic features

| Column | Meaning |
|---|---|
| `Marital Status` | Coded marital-status category. |
| `Nacionality` | Coded nationality category; spelling is as provided in the source file. |
| `Gender` | Gender code. |
| `Age at enrollment` | Student age at enrollment. |
| `International` | Indicator for international-student status. |
| `Displaced` | Indicator for displaced-student status. |
| `Educational special needs` | Indicator for educational special-needs status. |
| `Mother's qualification` | Coded mother's education/qualification category. |
| `Father's qualification` | Coded father's education/qualification category. |
| `Mother's occupation` | Coded mother's occupation category. |
| `Father's occupation` | Coded father's occupation category. |
| `Debtor` | Indicator for debtor status. |
| `Tuition fees up to date` | Indicator for whether tuition fees are up to date. |
| `Scholarship holder` | Indicator for scholarship-holder status. |

### Enrollment features

| Column | Meaning |
|---|---|
| `Application mode` | Coded application/admission route. |
| `Application order` | Order or preference of the application; UCI describes 0 as first choice and values through 9. |
| `Course` | Coded course/program. |
| `Daytime/evening attendance` | Attendance schedule code (1 daytime, 0 evening, per UCI). |
| `Previous qualification` | Coded type of previous qualification. |
| `Previous qualification (grade)` | Grade associated with the previous qualification. |
| `Admission grade` | Grade used for admission. |

### Academic features

The following first- and second-semester fields describe curricular-unit activity and outcomes. `credited`, `enrolled`, `evaluations`, `approved`, and `without evaluations` are counts; `grade` is a numeric grade.

| Semester | Columns |
|---|---|
| First | `Curricular units 1st sem (credited)`, `Curricular units 1st sem (enrolled)`, `Curricular units 1st sem (evaluations)`, `Curricular units 1st sem (approved)`, `Curricular units 1st sem (grade)`, `Curricular units 1st sem (without evaluations)` |
| Second | `Curricular units 2nd sem (credited)`, `Curricular units 2nd sem (enrolled)`, `Curricular units 2nd sem (evaluations)`, `Curricular units 2nd sem (approved)`, `Curricular units 2nd sem (grade)`, `Curricular units 2nd sem (without evaluations)` |

### Socioeconomic context features

| Column | Meaning |
|---|---|
| `Unemployment rate` | Macroeconomic unemployment-rate value supplied with the record. |
| `Inflation rate` | Macroeconomic inflation-rate value supplied with the record. |
| `GDP` | Macroeconomic GDP value supplied with the record. |

### Numerical and categorical interpretation

- **Floating-point continuous fields (7):** `Previous qualification (grade)`, `Admission grade`, both semester `grade` fields, `Unemployment rate`, `Inflation rate`, and `GDP`.
- **Integer-valued fields (29):** 17 categorical codes/indicators, the ordinal `Application order`, integer `Age at enrollment`, and 10 semester curricular-unit counts.
- **Text categorical target (1):** `Target`.

The integer-coded categories include application mode, course, nationality, qualification and occupation codes, marital status, and binary indicators. They should not automatically be treated as continuous measurements. The feature grouping above is descriptive; some demographic and socioeconomic attributes can reasonably belong to more than one group. UCI provides the code descriptions for the coded values in its variable table. ([UCI variable information](https://archive.ics.uci.edu/dataset/697/predict+students+dropout+and+academic+success))

## 3. Target Variable

`Target` is the observed final academic outcome label in the source data. Its three values are `Dropout`, `Enrolled`, and `Graduate`, matching the classes documented by UCI. In plain terms, they identify students who dropped out, remained enrolled, or graduated, respectively. ([UCI dataset page](https://archive.ics.uci.edu/dataset/697/predict+students+dropout+and+academic+success))

The class counts and percentages below were calculated from all 4,424 rows in the downloaded CSV. Percentages use the full record count as the denominator and are rounded to two decimal places.

| Target value | Records | Percentage |
|---|---:|---:|
| Dropout | 1,421 | 32.12% |
| Enrolled | 794 | 17.95% |
| Graduate | 2,209 | 49.93% |
| **Total** | **4,424** | **100.00%** |

The observed class distribution is imbalanced, with Graduate as the largest class and Enrolled as the smallest.

## 4. Data Quality Inspection

Inspection was performed on `data/raw/data.csv` with pandas after detecting the comma delimiter. The loader's validation checks were also applied during the import workflow.

| Check | Observed result |
|---|---|
| Records and columns | 4,424 rows x 37 columns (36 features plus `Target`) |
| Missing cells | 0 across all columns |
| Duplicate rows | 0 |
| Inferred data types | 29 `int64`, 7 `float64`, 1 object/text (`Target`) |
| Target values | Exactly `Dropout`, `Enrolled`, and `Graduate` |
| Delimiter | Comma (detected from the file) |
| Checked value constraints | Binary indicators contain 0/1; application order is within 0-9; qualification/admission grades are within 0-200; semester grades are within 0-20; curricular-unit counts are nonnegative. No violations were found. |

No missing-value, duplicate-row, target-label, type, or checked-range issues were found in this downloaded copy. Numeric category codes are retained as supplied. The loader checks general numeric types and selected documented ranges; it does not claim to independently validate every code against every category-code list in the UCI documentation.

## 5. Synthetic Student Identities

The source data does not provide names or student IDs suitable for application records. The loader creates deterministic demonstration identities so application records can be addressed without attaching the source rows to real people:

- IDs: `STU0001`, `STU0002`, and so on.
- Names: `Student 0001`, `Student 0002`, and so on.

These are fictional demonstration identities, not real student names or identifiers. Their sequence is generated from the row order in the input CSV. Existing records from an earlier local import are not rewritten; matching records are recognized by content and skipped on a repeated import.

## 6. Database Import

Run the loader from the repository root:

```powershell
python -m src.scripts.load_dataset
```

By default it reads `data/raw/data.csv`. A different file can be supplied with `--input PATH`. The raw file remains in the Git-ignored `data/raw/` directory.

The loader uses pandas to parse the file after delimiter detection. It checks the required feature columns and `Target`, empty input, data types and selected value ranges, missing values, duplicate source records, and target labels. Invalid data is reported and rejected rather than silently dropped or imputed.

The existing SQLite `students` table has columns `student_id`, `synthetic_name`, `course`, `outcome`, and `features_json`. The loader maps generated `student_id` to `student_id`, generated `student_name` to `synthetic_name`, the source `Course` code to `course`, and `Target` to `outcome`. All 36 source features are preserved in `features_json`. It uses the existing database connection and does not create or alter the database schema.

Inserts run in a transaction. Matching records and matching deterministic IDs are skipped to make repeated imports idempotent. If a deterministic student ID is already assigned to different data, or another database constraint fails, the import reports an error and rolls back. A successful run prints source/imported/skipped counts, missing and duplicate counts, and target class counts and percentages.

For the actual dataset in this checkout, the database already contained matching records from an earlier local import. The current loader run therefore reported 4,424 source records, 0 newly imported, and 4,424 skipped; the SQLite student count remained 4,424. The existing rows retain their earlier generated IDs and names.

## 7. Limitations and Future Work

v0.1.0 covers dataset loading, validation, synthetic demonstration identities, and SQLite import. It does not train or evaluate a model and does not perform feature encoding, scaling, imputation, or other model preprocessing.

Preprocessing and model development are planned for v0.2.0. That work should document any transformations, evaluation method, class-imbalance handling, and treatment of sensitive attributes before applying them.

These are historical student records, not a live institutional feed. They include information associated with enrollment as well as academic performance from the first and second semesters, while the target is the eventual outcome. Their presence does not by itself establish that every feature would be available at a real-time prediction point. Any future use should define the intended prediction time and exclude information that would not yet be available then. The dataset comes from a particular higher-education context, so its patterns should not be assumed to generalize to other institutions or cohorts.
