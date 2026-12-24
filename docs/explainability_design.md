# v0.3.0 Explainability Design

## 1. Purpose and design boundary

This document defines the architecture for adding explanations to the v0.2.0 student outcome prediction path. The selected estimator remains the registered `RandomForestClassifier` within the saved scikit-learn pipeline. Individual and global explanations use SHAP TreeExplainer as specified in the [method comparison](explainability_method_comparison.md). The design was implemented in `src/ml/explain.py`, `src/ml/global_importance.py`, `src/ml/predictor.py` and the API; no trained artifact was changed and no retraining was performed. See the [evaluation report](explainability_evaluation.md) for test evidence and the unavailable-artifact limitation.

The design keeps prediction and explanation tied to one resolved artifact version. It accepts only the 26 allowlisted model features from [`src/ml/preprocessing.py`](../src/ml/preprocessing.py), preserves the existing prediction API and saved `explanation_factors` list, and adds a versioned global feature summary. Results remain decision-support information for human review.

## 2. Diagrams

- [Explainability component diagram](../uml/explainability_component.drawio) — dashboard, API, prediction service, SHAP explainer, registry/artifact, background data, prediction persistence and global summary cache.
- [Prediction and explanation sequence](../uml/sequences/17_generate_prediction_explanation.drawio) — request, single model resolution, prediction, SHAP attribution, reconstruction check, persistence, response and failures.
- [Existing prediction sequence](../uml/sequences/07_request_outcome_estimate.drawio) — the system-level request flow extended by the v0.3.0 design.
- [Component diagram source](../uml/explainability_component.drawio) and [sequence diagram source](../uml/sequences/17_generate_prediction_explanation.drawio) are editable draw.io files; PNG exports are not part of this design task.

## 3. Explanation module architecture

### 3.1 Logical components

| Component | Responsibility |
|---|---|
| Dashboard | Requests predictions through the API; displays class probabilities, matching factors and a version-labelled global summary. It does not load models or calculate explanations. |
| Application API | Enforces Advisor/Admin roles, retrieves student features, calls prediction service, validates and persists complete results, returns saved history/explanation, and exposes global summary retrieval. |
| Prediction service | Validates the feature allowlist, resolves and verifies one active model artifact/version, computes class/probabilities, passes that same model context/input/output to the explainer, and returns a combined result. |
| Explanation module | Reuses the fitted preprocessor and forest; calculates class probability attributions and global importance; maps transformed columns to source features; validates reconstruction; returns values or explicit errors. |
| Model registry and artifact | SQLite selects the active model version. Existing joblib artifact contains fitted preprocessing and forest. The artifact and registry record are read-only in this increment. |
| SHAP background companion | Fixed, deterministic 100-row background from model fitting cohort, allowlisted to 26 features and versioned/checksummed separately from the immutable model. |
| Database/cache | Prediction row stores individual factors and model version. Existing `model_versions.global_feature_summary_json` can hold a summary at initial registration. For already registered v0.2.0, use a companion JSON cache keyed by model and background/reference checksums; do not mutate its registry row. |

### 3.2 Design principles

1. **Resolve once:** prediction and explanation use the same pipeline object, artifact checksum and model version; the explainer does not independently query the active registry row.
2. **Reuse fitted transforms:** do not refit imputers, scaler or encoder. Use the saved `ColumnTransformer` for inference and encoded names.
3. **Explain class probabilities:** TreeExplainer uses `feature_perturbation="tree_path_dependent"` and `model_output="raw"` so the exact tree-path attributions reconstruct the classifier's probability output. The versioned background remains checksum-bound and validated for model/background provenance, but it is not used as a feature-dependence sample. Match SHAP output index to `classifier.classes_` by label.
4. **Preserve source meaning:** aggregate encoded columns into original allowlisted fields before returning advisor-facing values.
5. **Fail closed:** an explanation or consistency error prevents persistence of a new estimate; a global summary from another version is never returned.
6. **Keep human review:** contributions describe the model calculation, not causation, certainty, eligibility or a recommended intervention.

## 4. Input and output structures

### 4.1 Individual explanation input

The internal explainer receives a validated one-row `pandas.DataFrame` with exactly the v0.2.0 `FEATURE_COLUMNS` (12 numeric, 7 categorical, 7 binary), raw UCI-coded values, and a context containing `model_version_id`, artifact SHA-256, fitted sklearn `Pipeline` (`preprocessor` and `classifier` steps), predicted class, all three probabilities, and a versioned background frame with ID/checksum. Missing individual values can use the saved imputers; required columns are mandatory. IDs, `Target`/outcome values, gender, nationality, marital status, age at enrollment and second-semester fields are excluded. Exact names are listed in the [method comparison input contract](explainability_method_comparison.md#42-input-contract).

### 4.2 Individual explanation result

The ML result extends the existing predictor envelope while preserving `explanation_factors` as a list of dictionaries:

```json
{
  "model_version_id": "student-outcome-v0.2.0",
  "predicted_outcome": "Dropout",
  "probabilities": {"Dropout": 0.72, "Enrolled": 0.18, "Graduate": 0.10},
  "explanation": {
    "explained_outcome": "Dropout",
    "output_space": "probability",
    "base_value": 0.31,
    "predicted_probability": 0.72,
    "reconstructed_probability": 0.72,
    "absolute_reconstruction_error": 0.0,
    "background_id": "student-outcome-v0.2.0-uci697-trainval-seed42-100-v1"
  },
  "explanation_factors": [
    {
      "feature_name": "Curricular units 1st sem (approved)",
      "feature_value": 1,
      "contribution": 0.18,
      "summary": "Associated with a higher estimated Dropout probability in this model."
    }
  ]
}
```

Values are illustrative. The production factor list contains all 26 original features, sorted by descending absolute contribution and feature-name tie-break. `feature_value` can be null when the fitted imputer handled a missing value. The dashboard may show the top five while the API stores the complete list. The existing API adds prediction ID, student ID, generation time, disclaimer and model version; existing storage supports the factor-list shape. Adding `explanation` diagnostics to API models is a coordinated contract update.

### 4.3 Global summary result

For each source feature, sum signed encoded-column SHAP values per row/class, take absolute value, and average over the fixed reference cohort. The overall magnitude is the unweighted arithmetic mean of the three class-specific values. Return all 26 original features in descending overall magnitude; ties break by feature name. Values are probability units and do not sum to one.

```json
{
  "model_version_id": "student-outcome-v0.2.0",
  "model_artifact_sha256": "<64-char model checksum>",
  "method": "SHAP TreeExplainer",
  "output_space": "probability",
  "background_id": "student-outcome-v0.2.0-uci697-trainval-seed42-100-v1",
  "background_sha256": "<64-char background checksum>",
  "reference_cohort": {
    "source": "UCI dataset 697, v0.2.0 held-out test feature partition",
    "records": 664,
    "dataset_sha256": "a1b1a6531bbb93a5c7fdf0093b47172776652a4ffb12342fb79655c85b74801b"
  },
  "aggregation": "mean absolute grouped attribution per class; overall unweighted mean across classes",
  "generated_at": "2026-12-22T12:00:00+00:00",
  "features": [
    {
      "rank": 1,
      "feature_name": "Curricular units 1st sem (approved)",
      "mean_absolute_contribution": 0.083,
      "by_outcome": {"Dropout": 0.091, "Enrolled": 0.067, "Graduate": 0.091}
    }
  ]
}
```

Values are illustrative. The database's `global_feature_summary_json` can hold a summary when a model is initially registered. Since v0.2.0 is already registered and immutable, its summary is a companion JSON cache bound to model, background and reference checksums. The API verifies those keys and never treats a stale summary as current.

## 5. Data flow and interactions

### 5.1 Individual request

1. Advisor requests an estimate in the Dashboard, which calls existing `POST /students/{student_id}/predictions`.
2. API enforces Advisor role, reads the student's `features_json` and calls `predict_student(features)`.
3. Predictor validates the allowlist, selects the active registry row once, verifies metadata/version/schema and SHA-256, then loads the existing fitted pipeline.
4. The pipeline predicts the class and all probabilities. The predictor passes the same pipeline/version, validated row, predicted class and probabilities to the explainer.
5. Explainer verifies the background companion; transforms row/background with the fitted preprocessor; calls TreeExplainer on the fitted forest; maps transformed columns to source features; checks finite values and reconstruction.
6. Predictor returns prediction and factors together. API verifies model identity and schema, saves the prediction and factors atomically, and returns the saved record.
7. Dashboard displays estimate, all class probabilities, model version/time, factors and decision-support/non-causation language.

History returns stored factors. `GET /predictions/{prediction_id}/explanation` remains read-only and never reruns SHAP, so later active model changes do not alter prior explanation data.

### 5.2 Global summary

Calculate a global summary once for a model/background/reference checksum set using a deterministic 664-row v0.2.0 held-out test feature cohort; do not pass test labels to SHAP. Cache atomically by version and checksums. The Dashboard calls a separate protected read endpoint; API validates active version/cache provenance and returns summary. If unavailable or mismatched, show an unavailable state, not an older version's summary.

## 6. API and error handling

The implementation reuses the prediction POST, student history GET, and prediction explanation GET routes, and adds `GET /students/{student_id}/explanation` for the latest saved explanation and `GET /models/{model_version_id}/feature-importance` for a version-bound global summary. Advisor and Administrator roles can read these routes. API owns authorization, HTTP status mapping and persistence; ML owns model math and explanation schema; UI consumes API JSON only. Request/response examples are in [`src/README.md`](../src/README.md).

| Condition | Handling |
|---|---|
| Student not found | 404; no new prediction. |
| Invalid/missing required feature, nonnumeric/nonfinite input, invalid binary value | 422; no new prediction. |
| No registered model; artifact checksum/metadata/schema mismatch; incompatible class set | 503; no fallback artifact. |
| Missing or corrupt SHAP background; unsupported estimator; SHAP failure or invalid output shape/value | 503; no partial prediction. |
| Output class mismatch or probability reconstruction error above `1e-5` | 503; no factors or prediction persisted. |
| Malformed API result or unregistered/mismatched model version | 502/503 and transaction rollback. |
| Unknown saved prediction ID | Existing read route returns 404; no recomputation. |
| Missing/stale global summary cache | 503 or explicit unavailable response; never stale-version fallback. |

Technical diagnostics must not include raw student values. User messages should explain that the estimate could not be generated and can be retried/referred to the team without suggesting a fabricated estimate.

## 7. Model version compatibility and consistency

- Check model metadata version, artifact checksum, ordered 26-field feature list, transformed feature names, and target classes before explanation setup.
- Require pipeline steps `preprocessor` and `classifier`; require `predict`, `predict_proba`, and `classes_` with exactly Dropout, Enrolled, Graduate.
- Use fitted transformer output names and fitted one-hot category metadata to map each transformed dimension once to a source allowlisted field. Reject unmapped, duplicate or forbidden mappings.
- Background ID/checksum/schema/source fingerprint and SHAP/scikit-learn compatibility must match. Global cache additionally verifies reference cohort checksum.
- For predicted class `c`, check `base_c + sum(phi_jc)` against the same forest `predict_proba` value for `c`. Require finite values, `0 <= p_c <= 1`, and absolute error `<= 1e-5` with `rtol=0`. Existing three-class probability sum tolerance remains 0.001. Do not round before checking.
- Prediction class, probability vector and version are unchanged by explanation generation. Resolve model once; all factor data identifies that same version/class. Any future model/schema change requires its own compatibility test and background/cache identity.
- Existing v0.2.0 artifact and database registry row are read-only. The 100-row background and global summary are separately versioned companion data, not reasons to retrain or mutate the model.

## 8. Testing strategy

The implementation test strategy and current evidence are in [the evaluation report](explainability_evaluation.md). Synthetic-fixture coverage exercises items 1–3 and 5–6, 8–9 below. Real artifact integration (item 4) is blocked by unavailable local files; dashboard display and performance targets remain separate integration checks.

1. **Input and schema:** exact 26 columns/group counts; one row; missing/forbidden/extra columns; bad/nonfinite values; binary checks; missing values through fitted imputers.
2. **Feature mapping:** derive names/categories from fitted `ColumnTransformer`; verify every transformed field maps exactly once, one-hot fields group correctly, and source-level signed sum handles cancellation.
3. **SHAP unit:** deterministic small supported forest; verify multiclass shape and class-label indexing; probability space; finite attributions; reconstructed selected probability at `atol=1e-5, rtol=0`; force mismatch and verify fail-closed behavior.
4. **Real artifact integration:** when existing artifact and companion background are available, check checksums/schema, pipeline compatibility, exact predictions and explanation reconstruction. If unavailable, leave integration evidence pending; do not retrain or fabricate it.
5. **Consistency:** predictions/probabilities unchanged; one model resolution; exact version association; explainer failure results in no new DB prediction.
6. **Global:** deterministic background/reference identifiers; labels/sensitive fields excluded; exactly 26 source fields; class-wise means/equal-class aggregate; stable sort; checksum mismatch and stale-cache rejection.
7. **API/database:** role checks; unknown prediction 404; history and stored explanation equality; atomic factor persistence; malformed/failing explanation leaves history unchanged; protected summary access.
8. **Dashboard:** matching student/model display, readable direction and values, disclaimer/non-causation wording, global overall/class view and unavailable states; accessible labels/keyboard operation.
9. **Performance/reproducibility:** warmed prediction plus explanation under NFR-03 five seconds; summary calculation and cache reads measured separately; repeat fixed input/config; record dependency and checksum versions.

## 9. Responsibilities

| Owner | Responsibility and handoff |
|---|---|
| Member 2 — ML/Data | Owns `src/ml/explain.py` and `src/ml/global_importance.py`, SHAP configuration, background compatibility, preprocessor reuse, fitted-name mapping, per-class contributions, global aggregation, version checks, consistency and ML tests. Coordinates with predictor to resolve one model context. No database, HTTP or UI logic. |
| Member 1 — Backend/API | Preserve factor-list contract and saved retrieval; connect predictor result; validate and persist full prediction/explanation atomically; expose protected global summary; map errors and roll back. Agree exact response metadata and route. API never recomputes stored explanations. |
| Dashboard owner | Add API client calls and render local top factors and global version-labelled summary; show loading/error states, class distinctions and disclaimer. No model loading, SHAP calculation or DB access in UI. |
| Shared review | Agree route/schema and global cache location; review background/dependence assumption, class mapping, presentation and diagram changes. Update tests, architecture and FR-20/21 traceability as implementation is accepted. |

## 10. Acceptance criteria

### Design

- Editable component and sequence diagram sources exist in `uml/` and are linked from this document and the sequence index.
- Responsibilities, structures, data flow, API interaction, failure cases and version checks are explicit and match the v0.2.0 artifact/allowlist.
- No model retraining, artifact mutation or raw UCI download in request path is introduced by this design.

### v0.3.0 implementation status

- Individual explanations use the same resolved v0.2.0 pipeline/version and pass absolute `1e-5` probability reconstruction before atomic save.
- Original source feature attributions are deterministic; prediction class/probabilities remain unchanged.
- Global summary is reproducible and checksum-bound to exact model/background/reference data.
- API/dashboard access, persistence, failures and presentation are tested; warmed prediction-plus-explanation meets five-second NFR-03.
- Wording is understandable, non-causal and supports human review only; no automatic decisions/interventions occur.

Synthetic unit and API fixture coverage passes. The two full-suite failures are existing real-model integration tests blocked by unavailable v0.2.0 metadata/artifacts. The dashboard explanation view and a real-artifact SHAP run have not been completed or verified in this checkout.
