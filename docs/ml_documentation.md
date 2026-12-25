# Machine Learning and Data Design

## 1. Purpose and current status

This document records the implemented v0.2.0 training and serving path for a three-class academic outcome classifier and the v0.3.0 individual explanation integration. The UCI fetch/validation path, reusable preprocessing/splitting component, training and evaluation commands, immutable artifacts, SQLite registry publishing, runtime prediction adapter and SHAP explanation code are implemented. The API loads a registered artifact, verifies its metadata and checksum, and serves versioned estimates with explanation factors when the SHAP background companion is available. The v0.3.0 method comparison and design contract, including schemas, background data, global aggregation, tolerance, acceptance criteria and tests, are in [the explainability method comparison](explainability_method_comparison.md). See [the evaluation report](model_evaluation.md), [the architecture](architecture.md), and [the increment plan](incremental_development_plan.md).

The estimate is decision-support information for human review. The system must not make or trigger decisions about a student, interventions, or student notifications.

## 2. Dataset source and license

Use the UCI Machine Learning Repository's [Predict Students' Dropout and Academic Success dataset (ID 697)](https://archive.ics.uci.edu/dataset/697/predict+students+dropout+and+academic+success), provided under the Creative Commons Attribution 4.0 International (CC BY 4.0) license. Cite Valentim Realinho, MÃ³nica Vieira Martins, Jorge Machado, and LuÃ­s Baptista (2021), *Predict Students' Dropout and Academic Success*, UCI Machine Learning Repository, DOI [10.24432/C5MC89](https://doi.org/10.24432/C5MC89). The dataset has 4,424 records, 36 source features, and the `Target` label. Fetch training data in memory through `src/ml/data_source.py`; do not commit the raw dataset or use the demo SQLite database as the training source.

## 3. Target, prediction timing, and feature selection

The target is UCI's final `Target` field, with exactly three classes: `Dropout`, `Enrolled`, and `Graduate`. The classifier predicts one of these labels and returns a probability for each.

**Prediction landmark:** end of the first semester, to estimate eventual academic outcome using information plausibly available by that point. Include enrollment-time information and first-semester curricular-unit counts and grades. Exclude every second-semester feature because it is not available at the landmark. Exclude `Target`, generated identity fields, and all application-only fields (`student_id`, `synthetic_name`, `outcome`, and `features_json` as a container) from the model matrix. The service must construct its input from a named feature allowlist; it must never pass a stored outcome to the estimator.

This landmark is a design assumption that must be confirmed against the team's intended use before training. UCI's target is a final outcome and its rows contain later academic information. Feature availability and label timing must be reviewed before interpreting scores. If the group selects another landmark, update the feature allowlist, documentation, and diagrams together.

## 4. Sensitive attributes and responsible use

The source includes sensitive or potentially sensitive attributes, including gender, nationality, marital status, and age at enrollment. For the initial predictive model, exclude these four fields from the feature allowlist. Keep them only in the source dataset and demo profile where needed for the existing dataset demonstration; do not send them to the predictor or include them in explanations.

If the team conducts a separate fairness review, use these fields only to form documented subgroup evaluations, report sample sizes and limitations, and keep the analysis offline. Do not use subgroup scores to make individual decisions. This design does not establish that the remaining features are free from proxy effects. The model must not automate a student's status, support eligibility, intervention, or notification. Advisors remain responsible for contextual review, and explanations describe associations rather than causes.

## 5. Preprocessing strategy

Build preprocessing and estimator as one scikit-learn `Pipeline`/`ColumnTransformer`, fitted only on each training partition and serialized together with the estimator. Use explicit feature lists rather than selecting every numeric column.

- Treat coded categorical fields (for example course, application mode, qualification and occupation codes) as categorical, not as continuous measurements. One-hot encode nominal codes with unknown-category handling for inference.
- Keep ordered counts/grades numeric and standardize them after median imputation. Impute categorical codes with the most frequent training value, then one-hot encode with unknown-category handling. Impute binary indicators with the most frequent training value while preserving their 0/1 representation.
- Validate required columns, types, allowed target labels, binary values, and finite numeric values. The current UCI snapshot has no missing cells, but median/most-frequent imputers support missing feature values without fitting on validation or test data. Missing targets, invalid values, and missing required feature columns are rejected.
- Fit every learned transformation on training data only. Do not use `Target`, second-semester fields, synthetic identifiers, or post-outcome fields during fitting or prediction.

## 6. Data splitting and model selection

Use a fixed seed (`42`) and stratified three-way splitting: reserve 30% first, then split that holdout equally into validation and test sets. This yields 70% training, 15% validation, and 15% test (for row counts where those percentages are integral; otherwise use the nearest stratified integer allocation). `src/ml/preprocessing.py::stratified_split` implements this split and checks that each class has enough rows for all three partitions. Fix the seed for both splitting operations and record it in artifact metadata. Keep the test set untouched during model and threshold selection. Stratification preserves approximate class proportions; it does not address institution or time-based distribution shift.

Compare at least:

1. **Baseline:** multiclass Logistic Regression with `lbfgs`, `C=1.0`, `max_iter=2000`, and `random_state=42`.
2. **Stronger candidate:** `RandomForestClassifier` (`n_estimators=300`, `max_features="sqrt"`, `min_samples_leaf=2`, `class_weight="balanced_subsample"`, `random_state=42`, `n_jobs=1`). The random forest is a candidate; call it stronger only if evaluation supports that claim.

Choose the candidate with the highest validation macro-F1. Break an exact tie with higher Dropout recall; if both metrics tie, choose Logistic Regression as the simpler model. Do not tune against or inspect test results before selection. Once selected, refit the complete pipeline on training plus validation rows, then evaluate the held-out test partition once. Report validation metrics for both candidates and final test metrics for the selected model.

## 7. Evaluation metrics

Report, for each candidate and the selected model:

- macro-F1 across the three classes;
- per-class recall for Dropout, Enrolled, and Graduate;
- a confusion matrix with rows labeled as actual classes and columns as predicted classes, in the fixed order Dropout, Enrolled, Graduate.

Include the split seed and sample counts/class distribution for every partition. The dataset is imbalanced, particularly for Enrolled; accuracy alone is insufficient. Do not imply that a probability is a calibrated individual risk unless calibration is separately evaluated and documented. Scores describe this dataset and split, not expected performance at another institution.

## 8. Reproducibility and versioned publishing

Record the UCI dataset ID, retrieval date, dataset fingerprint (where available), feature allowlist, excluded features, target labels, preprocessing configuration, split proportions and seed, package versions, model class/parameters, evaluation results, intended use, and limitations. Training and evaluation should be runnable by documented commands and deterministic where the libraries permit. Record any nondeterminism or environment dependence.

Run training and final evaluation from the repository root with `python -m src.ml.train`. It reads `data/raw/data.csv`, or the local path in `UCI_DATASET_PATH`, or `--input PATH`; `--output-dir` and `--model-version` can override defaults. The default model version is `student-outcome-v0.2.0`. This writes an immutable artifact and metadata but does not register it.

The completed run's measured comparison, final test metrics, confusion matrix, and artifact checksum are recorded in [model_evaluation.md](model_evaluation.md). These are observed results for this dataset and split, not expected performance at another institution.

Publish an evaluated artifact with `python -m src.ml.publish --metadata models/<model_version_id>/metadata.json`. The command verifies the immutable artifact exists and matches its SHA-256, requires completed final-test metrics, validates the version ID and metadata, then registers it in the existing SQLite `model_versions` table in a transaction. It rejects duplicate version IDs; it never overwrites a released version. Restrict artifact loading to trusted files produced by this project because joblib deserialization can execute code.

The publisher writes version ID, artifact path, publication time, intended use, macro-F1, per-class recall, confusion matrix, and limitations into the existing `model_versions` columns. The DB schema remains unchanged. At runtime, the predictor selects the active model as the row with greatest `published_at`, with `model_version_id` as a deterministic tie-breaker. It verifies the adjacent metadata version, feature/outcome schema, artifact checksum, then loads only that registered joblib pipeline. Prediction rows continue referencing `model_version_id` through the existing foreign key, preserving the exact version used even when a later model becomes active.

## 9. Prediction service and existing application integration

The offline training pipeline reads and validates the local UCI dataset, performs splitting, fits and compares candidates, evaluates the selected model, and writes a versioned artifact and metadata. Publication is a separate explicit command that registers the evaluated version. The pipeline does not write training rows to the application `students` table.

At runtime, `POST /students/{student_id}/predictions` remains the Advisor-facing route. It reads the student's `features_json`, and `src/ml/predictor.py` remains the adapter boundary. Preserve the existing result contract:

```text
model_version_id
predicted_outcome                 # Dropout | Enrolled | Graduate
probabilities                     # all three named classes, sum to 1
explanation_factors                # list of structured factors; empty until v0.3 explainer is connected
```

The prediction service selects a registered artifact, applies the same serialized preprocessing, filters inputs to the training feature allowlist, and returns the version ID with the estimate. The API verifies the version is registered, stores the class probabilities, timestamp and version in `predictions`, and writes the prediction audit event. In v0.3, the adapter's `explanation_factors` are stored in that same prediction row; `GET /students/{student_id}/predictions` returns the factors with each history item, and `GET /predictions/{prediction_id}/explanation` retrieves them with the matching prediction ID, student ID, outcome, model version, and timestamp. The API does not recompute an explanation during retrieval. Until the v0.3 explainer supplies factors, the list is empty. The dashboard should display the outcome, all probabilities, model version, generation time, history, and a clear decision-support notice.

If the model is unavailable, unregistered, incompatible with the feature schema, or given invalid data, return an understandable error and do not persist or display a new estimate. Preserve the current `ModelUnavailableError` and `InvalidPredictionInputError` adapter behavior. Target response time is under five seconds excluding startup and initial model loading (NFR-03); measure it in the documented demonstration setup.

## 9.1 Individual SHAP explanation usage (v0.3.0)

The individual explainer is in `src/ml/explain.py` and is called by `src/ml/predictor.py`. Call the predictor so explanation and prediction share the same loaded model and version:

```python
from src.ml.predictor import predict_student

result = predict_student(student_feature_dict, student_id="STU0001")
print(result["predicted_outcome"])
print(result["prediction_probability"])
print(result["model_version_id"])
print(result["explanation_method"])
for factor in result["explanation_factors"][:5]:
    print(factor["feature_name"], factor["feature_value"],
          factor["contribution"], factor["contribution_direction"])
```

Each factor's `contribution` is a signed SHAP attribution in probability units for the predicted class. `contribution_direction` is `increases`, `decreases`, or `no_change` relative to the SHAP baseline. Wording describes model association, never cause. Factors sort by descending absolute contribution, with feature name as a deterministic tie-break. The rich explanation result includes student ID, predicted class/probability, model version, method and ranked factors; the API stores factors with the matching prediction.

Install the declared `shap` dependency from `requirements.txt`. The artifact's adjacent `explainability/` directory must contain a trusted `background.joblib` with exactly 100 rows of raw allowlisted features and a `background_metadata.json` containing matching `model_version_id`, `model_artifact_sha256`, `background_sha256`, `background_id`, and ordered `feature_list`. The background is checksum-bound and validated for model/version provenance; tree-path-dependent SHAP does not use it as a feature-dependence sample. The saved preprocessing pipeline transforms the student row. Missing or mismatched model/background files make explanation generation unavailable and prevent a new prediction from being stored.

`predict_student` raises `InvalidPredictionInputError` for invalid feature input or a missing student ID, and `ModelUnavailableError` when the model, background, SHAP result, schema, or reconstruction check is unavailable/incompatible. SHAP probability reconstruction must differ from the predicted-class probability by at most `1e-5` absolute error.

## 9.2 Global SHAP feature importance (v0.3.0)

Run the global importance export without training or changing the registered artifact:

```powershell
.\.venv\Scripts\python.exe -m src.ml.global_importance --model-version student-outcome-v0.2.0 --input data/raw/data.csv
```

The command loads the exact registered model version and checksum, validates the local UCI dataset fingerprint against model metadata, reconstructs the v0.2.0 stratified split with seed 42, and explains the 664-row held-out test feature partition without passing test labels to SHAP. The fitted preprocessing step transforms test rows. Tree-path-dependent SHAP uses the fitted trees' training-path distribution and does not consume the companion background as an interventional sample. For each of Dropout, Enrolled and Graduate, encoded SHAP values are first summed with sign to each original source feature and row, then absolute-valued and averaged across test rows. Overall importance is the equal arithmetic mean of the three class-specific values, so class prevalence does not determine ranking.

JSON, CSV and a horizontal-bar SVG chart are written under `models/<model_version_id>/explainability/results/`. Exports record model version, artifact SHA-256, dataset ID/fingerprint, held-out sample count, split, seed, feature list and background ID. The chart shows overall equal-class importance, not causal effects. No model is retrained.

Global feature importance is a cohort-level summary of how this fitted model uses inputs under the selected tree-path-dependent SHAP assumptions. It does not explain a particular student, indicate whether a feature raises or lowers an individual class probability, establish causation, or measure fairness. Correlated features may divide or mask importance; equal-class averages can differ from class-specific rankings; historical UCI data and class imbalance limit transfer. Excluded sensitive attributes can still have correlated proxies, and global scores can hide subgroup error differences.

## 10. Limitations

The dataset is historical and comes from a particular higher-education setting. Its outcome prevalence, policies, programs, and feature meanings may not transfer to another cohort or institution. The target and available fields constrain the prediction landmark; removing second-semester fields may reduce apparent performance while making the timing more defensible. Sensitive-feature exclusion does not prevent proxy discrimination. Class imbalance can make aggregate scores hide poor recall for a smaller class. No model score establishes causation, a student's future, or whether a particular intervention will help. The prototype has no prospective validation, deployment monitoring, or authority to make decisions.

## 11. Requirement links

| Requirement | Design coverage |
|---|---|
| FR-11 | Reproducible baseline/candidate comparison, stratified splits, fixed seed, macro-F1, per-class recall and confusion matrix. |
| FR-12 | Immutable versioned artifacts, metadata, and registration in `model_versions`. |
| FR-13 | Advisor request remains on the existing prediction route and adapter. |
| FR-14 | Three named outcome labels are returned. |
| FR-15 | A probability for every class is returned and persisted. |
| FR-16 | Artifact version and generation time are stored and displayed. |
| FR-17 | Every displayed estimate carries the decision-support notice. |
| FR-18 | SQLite prediction history remains linked to student and model version. |
| NFR-03 | Local inference; response-time target excludes initial model loading and must be measured. |
| NFR-04 | Invalid/unavailable model paths return clear errors and do not save an estimate. |
| NFR-10 | Sensitive fields and their exclusion from prediction are documented; no automatic decisions or actions. |
| NFR-11 | Fetching, training, serving, API/database, and dashboard retain separate responsibilities. |
| NFR-12 | Dataset, features, preprocessing, split, seed, metrics, artifact metadata, and prediction model version are recorded. |

## References

- [UCI dataset page](https://archive.ics.uci.edu/dataset/697/predict+students+dropout+and+academic+success)
- [Dataset citation DOI](https://doi.org/10.24432/C5MC89)
- [Project requirements](requirements.md)
- [System architecture](architecture.md)
- [Data acquisition and loader notes](../data/README.md)
