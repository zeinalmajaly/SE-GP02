# v0.2.0 Model Evaluation

## Run details

| Item | Value |
|---|---|
| Model version | `student-outcome-v0.2.0` |
| Run timestamp (UTC) | 2026-12-19 19:54:39 |
| Dataset | UCI dataset 697, local `data/raw/data.csv` |
| Dataset rows | 4,424 |
| Dataset SHA-256 | `a1b1a6531bbb93a5c7fdf0093b47172776652a4ffb12342fb79655c85b74801b` |
| Random seed | 42 |
| Split | Stratified 70% train / 15% validation / 15% test |
| Runtime | Python 3.13.0, scikit-learn 1.10.0, pandas 3.1.2, NumPy 2.5.5, joblib 1.6.0 |
| Selected model | `RandomForestClassifier` |
| Evaluation report generated (UTC) | 2026-12-19 20:37:10 |

UCI's *Predict Students' Dropout and Academic Success* dataset contains 4,424 higher-education records, 36 source predictors and the three-class `Target`. The checked-in local CSV passed loader validation with no missing values and no duplicate source rows. The target distribution was Dropout 1,421, Enrolled 794 and Graduate 2,209.

The local CSV passed the repository dataset validator: no missing cells or duplicate rows were found. The selected model used the documented end-of-first-semester allowlist, excluding the target, identifiers, gender, nationality, marital status, age at enrollment, and second-semester fields.

## Validation comparison

Candidate selection used validation macro-F1, with Dropout recall as the first tie-breaker. The Logistic Regression baseline wins only if both metrics tie. The test partition was not used to choose the model or its parameters.

| Candidate | Macro-F1 | Dropout recall | Enrolled recall | Graduate recall |
|---|---:|---:|---:|---:|
| Logistic Regression | 0.6575 | 0.7277 | 0.3277 | 0.8976 |
| Random Forest | **0.6666** | 0.7089 | 0.4034 | 0.8705 |

Full validation metrics and measured times:

| Candidate | Accuracy | Macro-F1 | Weighted F1 | Train time (s) | Validation prediction time (s) |
|---|---:|---:|---:|---:|---:|
| Logistic Regression | 0.7410 | 0.6575 | 0.7270 | 0.3241 | 0.0139 |
| Random Forest | 0.7349 | 0.6666 | 0.7282 | 1.9200 | 0.0812 |

Validation per-class precision, recall and F1:

| Candidate | Class | Precision | Recall | F1 |
|---|---|---:|---:|---:|
| Logistic Regression | Dropout | 0.7561 | **0.7277** | 0.7416 |
| Logistic Regression | Enrolled | 0.4937 | 0.3277 | 0.3939 |
| Logistic Regression | Graduate | 0.7842 | 0.8976 | 0.8371 |
| Random Forest | Dropout | 0.7475 | 0.7089 | 0.7277 |
| Random Forest | Enrolled | 0.4848 | 0.4034 | 0.4404 |
| Random Forest | Graduate | 0.7961 | 0.8705 | 0.8317 |

Random Forest was selected by its higher validation macro-F1. It had lower Dropout recall than Logistic Regression, so the selection reflects the documented macro-F1 priority and does not imply that every class improved.

## Final held-out test evaluation

After selection, Random Forest was refit on the combined training and validation partitions (3,760 rows), then evaluated once on the held-out test partition (664 rows).

| Metric | Result |
|---|---:|
| Accuracy | 0.7560 |
| Macro-F1 | 0.6807 |
| Weighted F1 | 0.7486 |
| Dropout recall | 0.7664 |
| Enrolled recall | 0.3782 |
| Graduate recall | 0.8852 |
| Test prediction time | 0.0863 seconds total (0.000130 seconds per row) |

Final test per-class precision, recall and F1:

| Class | Precision | Recall | F1 | Support |
|---|---:|---:|---:|---:|
| Dropout | 0.7810 | **0.7664** | 0.7736 | 214 |
| Enrolled | 0.4639 | 0.3782 | 0.4167 | 119 |
| Graduate | 0.8207 | 0.8852 | 0.8517 | 331 |

Confusion matrix rows are actual outcomes and columns are predicted outcomes, ordered Dropout, Enrolled, Graduate:

| Actual \\ Predicted | Dropout | Enrolled | Graduate |
|---|---:|---:|---:|
| Dropout | 164 | 29 | 21 |
| Enrolled | 31 | 45 | 43 |
| Graduate | 15 | 23 | 293 |

Enrolled recall remains comparatively low (45 of 119 Enrolled test examples correctly identified). This limitation should be visible in any discussion of the model; an estimate must not be treated as a student's automatic status or decision.

## Experimental setup

- `Target` classes and metric/matrix order: Dropout, Enrolled, Graduate.
- Split: `train_test_split` twice with stratification by Target, random seed 42. The run contained 3,096 training rows, 664 validation rows and 664 test rows.
- The two validation candidate pipelines were independently fitted on the training rows only. Preprocessing imputers, scaling and category encoders were fit inside each pipeline, preventing validation leakage.
- Following validation selection, the published Random Forest pipeline (fit on 3,760 train plus validation rows) was evaluated against the held-out 664-row test partition. No test score influenced selection.
- Features follow [the ML preprocessing design](ml_documentation.md): 12 numeric, 7 categorical and 7 binary predictors available at the proposed end-of-first-semester landmark. Gender, nationality, marital status, age at enrollment, second-semester fields, identifiers, and target-derived outcome fields were excluded.
- Numeric values use median imputation and standard scaling; categorical values use most-frequent imputation and one-hot encoding with unseen-category ignoring; binary indicators use most-frequent imputation.

Candidate parameters:

| Model | Parameters |
|---|---|
| Logistic Regression | `solver=lbfgs`, `C=1.0`, `max_iter=2000`, `random_state=42` |
| Random Forest | `n_estimators=300`, `max_features=sqrt`, `min_samples_leaf=2`, `class_weight=balanced_subsample`, `random_state=42`, `n_jobs=1` |

The validation training and prediction times are measurements from this execution environment, not service latency guarantees. The test prediction timing measures only `predict()` on this run. The installed scikit-learn version emitted a deprecation warning for the existing explicit Logistic Regression `C=1.0` parameter; metrics were produced successfully.

## Limitations and potential sources of bias

The test set contains only 119 Enrolled cases, and recall for that class was 0.3782. Class imbalance and classification errors make a single aggregate score insufficient. The source records are historical and drawn from a specific higher-education context; program, policy and cohort shifts may change performance. Sensitive attributes are excluded from prediction, but correlated features can act as proxies. This evaluation does not provide a fairness audit by subgroup, prospective validation, probability calibration, or causal evidence about student outcomes or interventions.

Model outputs are decision-support estimates for human review. They are not automatic decisions about student status, eligibility, interventions, or notifications.

## Reproducibility

From the repository root, install `requirements.txt`, ensure the local UCI CSV is at `data/raw/data.csv` (or pass `--input PATH`), then run:

```powershell
python -m src.ml.train --input data/raw/data.csv
python -m src.ml.evaluate --input data/raw/data.csv --model-version student-outcome-v0.2.0
python -m src.ml.publish --metadata models/student-outcome-v0.2.0/metadata.json
```

Evaluation refuses a dataset whose SHA-256 fingerprint differs from the model metadata. The evaluation command reuses the fixed seed and split implementation, writes its outputs beneath `models/student-outcome-v0.2.0/evaluation/`, and only scores the selected artifact on test data. The publishing command separately verifies the artifact checksum and evaluation metadata before inserting into SQLite. Training uses an immutable version ID, so use a new model version for a future training run.

## Published files

- Artifact: `models/student-outcome-v0.2.0/model.joblib`
- Metadata: `models/student-outcome-v0.2.0/metadata.json`
- Artifact SHA-256: `8e1206e822c759e2fa62d9e6fbba9c038aa964d7a3a61d01e5459d1d7a2f462b`
- Evaluation directory: `models/student-outcome-v0.2.0/evaluation/` (JSON, CSV, classification-report JSON, and SVG visualizations)
- Registry: `model_versions` in the local SQLite application database

The evaluation directory contains a full JSON result, a comparison CSV, validation classification reports and confusion matrices for both candidates, a final test classification report and confusion matrix for the selected model, a class-distribution chart, and a validation metric-comparison chart.

The metadata file contains the full precision metrics, class distributions by split, feature and preprocessing configuration, estimator parameters, dataset fingerprint, library versions, artifact checksum, intended use, and limitations. The model artifact and metadata are local generated files and should be reviewed before any reuse.
