# Machine Learning and Data Design

## 1. Purpose and current status

This document defines the v0.2.0 design for training and serving a three-class academic outcome classifier. It is a design specification; no training pipeline or trained model is implemented yet. The current repository can fetch the UCI data, load demo student records into SQLite, store model-version metadata and prediction history, and route an Advisor's request through an adapter. The adapter currently reports that no evaluated model is available. See [the architecture](architecture.md) and [the increment plan](incremental_development_plan.md).

The estimate is decision-support information for human review. The system must not make or trigger decisions about a student, interventions, or student notifications.

## 2. Dataset source and license

Use the UCI Machine Learning Repository's [Predict Students' Dropout and Academic Success dataset (ID 697)](https://archive.ics.uci.edu/dataset/697/predict+students+dropout+and+academic+success), provided under the Creative Commons Attribution 4.0 International (CC BY 4.0) license. Cite Valentim Realinho, Mónica Vieira Martins, Jorge Machado, and Luís Baptista (2021), *Predict Students' Dropout and Academic Success*, UCI Machine Learning Repository, DOI [10.24432/C5MC89](https://doi.org/10.24432/C5MC89). The dataset has 4,424 records, 36 source features, and the `Target` label. Fetch training data in memory through `src/ml/data_source.py`; do not commit the raw dataset or use the demo SQLite database as the training source.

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
- Keep ordered counts/grades numeric. Scale numeric values for a linear baseline; a tree-based candidate can use the same validated feature schema, with scaling omitted if it is not needed.
- Validate required columns, types, allowed target labels, and finite numeric values. Reject missing or unexpected inputs clearly; do not silently impute in this dataset version, which is documented as having no missing values.
- Fit every learned transformation on training data only. Do not use `Target`, second-semester fields, synthetic identifiers, or post-outcome fields during fitting or prediction.

## 6. Data splitting and model selection

Use a fixed seed (`42`) and stratified three-way splitting: reserve 20% as a final test set, then split the remaining 80% into training and validation data (75%/25% of that remainder, yielding 60%/20%/20% overall). Fix the seed for both splitting operations and record it in artifact metadata. Keep the test set untouched during model and threshold selection. Stratification preserves approximate class proportions; it does not address institution or time-based distribution shift.

Compare at least:

1. **Baseline:** `DummyClassifier(strategy="prior")`, to establish a class-frequency reference.
2. **Stronger candidate:** `RandomForestClassifier` with a fixed estimator count, `random_state=42`, and single-threaded execution for repeatability. Use preprocessing appropriate to categorical and numeric columns. Select the candidate and any hyperparameters using training/validation results only; do not claim it is stronger until the held-out results support that description.

Choose the published candidate using validation macro-F1, alongside per-class recall and error patterns. Do not tune against the test set. Report both models on the same untouched test split after selection.

## 7. Evaluation metrics

Report, for each candidate and the selected model:

- macro-F1 across the three classes;
- per-class recall for Dropout, Enrolled, and Graduate;
- a confusion matrix with rows labeled as actual classes and columns as predicted classes, in the fixed order Dropout, Enrolled, Graduate.

Include the split seed and sample counts/class distribution for every partition. The dataset is imbalanced, particularly for Enrolled; accuracy alone is insufficient. Do not imply that a probability is a calibrated individual risk unless calibration is separately evaluated and documented. Scores describe this dataset and split, not expected performance at another institution.

## 8. Reproducibility and versioned publishing

Record the UCI dataset ID, retrieval date, dataset fingerprint (where available), feature allowlist, excluded features, target labels, preprocessing configuration, split proportions and seed, package versions, model class/parameters, evaluation results, intended use, and limitations. Training and evaluation should be runnable by documented commands and deterministic where the libraries permit. Record any nondeterminism or environment dependence.

Publish each accepted model as an immutable, versioned artifact (for example `models/<model_version_id>/model.joblib`) with a metadata JSON file. Do not overwrite a released version. Metadata must include a model version ID, artifact checksum, dataset/source details, feature schema, preprocessing and model configuration, seed/splits, metrics and confusion matrix, publication time, intended use, and limitations. Restrict artifact loading to trusted files produced by this project because joblib deserialization can execute code.

Register a published model in SQLite `model_versions` with its version ID, artifact path, publication time, intended use, metrics, and limitations. The current table already has fields for macro-F1, per-class recall, confusion matrix, and global feature summary. The design ERD will add explicit dataset/version provenance, feature schema, preprocessing configuration, seed/split configuration, and artifact checksum fields so that the registration can identify and reproduce the published artifact. A prediction references `model_version_id`; this preserves which artifact generated each result.

## 9. Prediction service and existing application integration

The offline training pipeline fetches data through `load_uci_training_data()`, validates the prediction feature schema, performs splitting, fits and compares candidates, evaluates the selected model, writes a versioned artifact and metadata, and registers the model. It does not write training rows to the application `students` table.

At runtime, `POST /students/{student_id}/predictions` remains the Advisor-facing route. It reads the student's `features_json`, and `src/ml/predictor.py` remains the adapter boundary. Preserve the existing result contract:

```text
model_version_id
predicted_outcome                 # Dropout | Enrolled | Graduate
probabilities                     # all three named classes, sum to 1
explanation_factors                # optional list; explanations are a later increment
```

The prediction service selects a registered artifact, applies the same serialized preprocessing, filters inputs to the training feature allowlist, and returns the version ID with the estimate. The API verifies the version is registered, stores the class probabilities, timestamp and version in `predictions`, and writes the prediction audit event. The dashboard should display the outcome, all probabilities, model version, generation time, history, and a clear decision-support notice.

If the model is unavailable, unregistered, incompatible with the feature schema, or given invalid data, return an understandable error and do not persist or display a new estimate. Preserve the current `ModelUnavailableError` and `InvalidPredictionInputError` adapter behavior. Target response time is under five seconds excluding startup and initial model loading (NFR-03); measure it in the documented demonstration setup.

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
