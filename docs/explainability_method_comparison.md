# Explainability Method Comparison for v0.3.0

## 1. Scope and model inspected

This comparison is for the model actually selected in v0.2.0, not a generic student classifier. The versioned artifact is `student-outcome-v0.2.0`, whose selected estimator is a `RandomForestClassifier` inside a scikit-learn `Pipeline`. The forest has 300 trees, `max_features="sqrt"`, `min_samples_leaf=2`, `class_weight="balanced_subsample"`, `random_state=42`, and `n_jobs=1`. The pipeline applies a `ColumnTransformer`: median imputation and scaling for numeric columns; most-frequent imputation and one-hot encoding for categorical columns; and most-frequent imputation for binary indicators. The model returns Dropout, Enrolled, and Graduate probabilities.

Random Forest was selected over the Logistic Regression baseline because it had higher validation macro-F1 (0.6666 vs 0.6575); it did not have higher Dropout recall (0.7089 vs 0.7277). On the held-out test set, Enrolled recall was 0.3782. These results should inform how explanations are presented: explanations can clarify this model's output, but cannot compensate for errors or the weak Enrolled recall. The selected model and measurements are recorded in [`model_evaluation.md`](model_evaluation.md).

The feature boundary is also material. The model uses 26 allowlisted features available at the designed end-of-first-semester landmark. Gender, nationality, marital status, age at enrollment, identity fields, target-derived fields, and second-semester features are excluded. See [`ml_documentation.md`](ml_documentation.md) and the UCI dataset description ([UCI dataset 697](https://archive.ics.uci.edu/dataset/697/predict+students+dropout+and+academic+success)).

## 2. Comparison

| Method | Individual prediction explanations | Global feature importance | Compatibility with selected model | Computational cost | Interpretability | Advantages | Limitations |
|---|---|---|---|---|---|---|---|
| **SHAP (Tree SHAP)** | Yes. Produces signed attributions for each feature and each class/output. For this application, explain the predicted class probability and rank the largest positive and negative contributions for that student. | Yes. Aggregate mean absolute attributions over a documented reference cohort, ideally retaining class-specific results for Dropout, Enrolled, and Graduate. | Strong for the selected Random Forest. Apply the fitted pipeline's preprocessor, then explain the forest, and map one-hot encoded attributions back to the original 26 fields. SHAP supports tree ensembles; multiclass output and the selected output space must be handled explicitly. | More work per prediction than a single forest prediction or coefficient lookup. Tree SHAP is designed to be efficient for tree models; cost grows with tree/feature complexity. Global summaries require a cohort pass and should be computed/cached per model version, not regenerated on every page render. | Strongest local explanation of the methods compared: signed per-student contributions with a baseline and additive reconstruction, subject to the chosen background/dependence convention. Still needs plain-language wording. | One method can serve both FR-20 local and FR-21 global needs; class-specific; can be checked against the same model probability; avoids relying on the forest's impurity score alone. | More implementation and dependency complexity; attribution depends on background/reference data and feature-dependence assumptions; correlated features can share or shift attribution; transformed-column grouping must be correct; not causal. |
| **Permutation feature importance** | Standard scikit-learn permutation importance is a global score-degradation measure, not a native per-student explanation. It can be adapted to local perturbation experiments, but that is a separate, less canonical design and requires defining meaningful perturbations. | Yes. Shuffle one original input feature at a time and measure the reduction in a chosen held-out score. It works through the complete pipeline and can report macro-F1 or per-class metrics. | Strong and model-agnostic. It can evaluate the fitted pipeline using the original 26 fields, avoiding the need to interpret the forest's internal transformed columns. | Usually much more expensive than built-in importance: approximately one reference evaluation per feature per repeat (26 × repeats, potentially with multiple metrics). Repeating for several classes or cohorts costs more. Feasible offline for this dataset but not ideal for every prediction request. | Relatively easy to explain globally: “performance fell by this amount when this field was shuffled.” It has no signed direction for an individual and no student-level attribution. | Useful as a global robustness/comparison check; avoids the known high-cardinality bias of impurity importance; model-agnostic and can be measured on held-out data. | Depends on the score, data split, and random permutations; correlated fields can mask each other's importance; shuffled combinations may be unrealistic; not an individual explanation and not evidence of causality. |
| **Built-in Random Forest feature importance (`feature_importances_`)** | No. The forest exposes aggregate impurity-decrease importance, not a reason for one student's prediction. | Yes. Available directly from the fitted forest, but initially over transformed columns; categorical source fields need grouping across their one-hot columns. | Directly compatible with the selected classifier after preprocessing. | Very low additional cost after fitting; calculated from splits already present in the trees. | Simple ranking, but no direction, class-specific student reason, or clear real-world interpretation. | Fast, requires no extra explanation package, and is convenient as a diagnostic or baseline global ranking. | Mean decrease in impurity can favor high-cardinality features and can be misleading. One-hot expansion complicates aggregation. A single global score does not say why a particular Dropout, Enrolled, or Graduate estimate occurred. |
| **Model coefficients** | Not for the selected Random Forest. The method applies to the Logistic Regression candidate, not this forest. | For Logistic Regression, coefficients can be compared by class after accounting for scale and encoding. | Inapplicable to selected Random Forest. The baseline has coefficients, but explaining a different estimator's prediction with those coefficients would be invalid. | Very low for the Logistic Regression model; retrieving fitted coefficients is cheap. | Can be useful for a linear model when feature scaling and encoded categories are understood. Multiclass coefficients require class-specific interpretation and softmax means a coefficient's probability effect depends on other inputs. | Transparent direct parameters for the baseline; useful for model comparison or a deliberately selected linear model. | No forest coefficient vector exists. Logistic coefficients operate on transformed features/log-odds, not directly on outcome probabilities; regularization, scaling, one-hot encoding and correlated inputs affect interpretation. They cannot explain the current forest. |

Permutation importance here means the standard global method described by scikit-learn: measure score drop after shuffling a feature. The scikit-learn documentation notes both its held-out-data use and its dependence on the scoring metric; it also contrasts it with impurity importance ([Permutation feature importance](https://scikit-learn.org/stable/modules/permutation_importance.html)). The Random Forest documentation describes `feature_importances_` as normalized total criterion reduction and warns that impurity importance can mislead for high-cardinality features ([RandomForestClassifier](https://scikit-learn.org/stable/modules/generated/sklearn.ensemble.RandomForestClassifier.html)).

SHAP was introduced as a unified additive feature-attribution framework by Lundberg and Lee (2017), and Tree SHAP provides a tree-specific approach ([NeurIPS paper](https://proceedings.neurips.cc/paper_files/paper/2017/hash/8a20a8621978632d76c43dfd28b67767-Abstract.html); [SHAP TreeExplainer documentation](https://shap.readthedocs.io/en/stable/generated/shap.TreeExplainer.html)). The Logistic Regression API documents the estimator's fitted coefficient attributes and multinomial behavior ([scikit-learn LogisticRegression](https://scikit-learn.org/stable/modules/generated/sklearn.linear_model.LogisticRegression.html)).

## 3. Recommendation

Use **SHAP TreeExplainer for individual explanations**, with a **global summary aggregated from the same SHAP attributions**. This is the best fit for the version in the repository because the required advisor-facing explanation is per student, while the same method can also produce FR-21's model-level summary. The model is a tree ensemble for which Tree SHAP is specifically designed. In contrast, permutation importance and `feature_importances_` are global summaries; coefficients belong to the unselected linear baseline.

For each prediction, explain the predicted class probability separately for the actual class selected by the model. Keep the model's class order explicit: Dropout, Enrolled, Graduate. Present a small set of largest-magnitude source-feature attributions, including direction and the observed feature value. Group encoded category contributions back to the original named input feature. Validate that the baseline plus signed attributions reconstructs the selected class probability within a documented tolerance, and that explanation and prediction use the same artifact version and input row. This implementation uses Tree SHAP's exact `feature_perturbation="tree_path_dependent"` mode with `model_output="raw"` for the fitted random forest. Raw forest output is the class probability in this estimator, and the tree-path baseline plus signed attributions reconstructs that probability without the interventional-mode additivity mismatch observed with SHAP 0.54.1 ([TreeExplainer API](https://shap.readthedocs.io/en/stable/generated/shap.TreeExplainer.html)).

For global importance, calculate the mean absolute SHAP attribution over a documented, fixed reference cohort, separately for each class and optionally an overall ranking that averages the three class rankings/scores. State the class aggregation rule, cohort, model version, and date. Do not mix one-hot encoded columns into the user-facing feature ranking without source-feature aggregation. Use permutation importance on held-out data as an optional independent global cross-check, not as the individual explanation method.

The term “exact” for Tree SHAP refers to the attribution computation under its assumptions; it does not mean that the model is correct, that the explanation uniquely captures a real-world reason, or that the model's output is a calibrated probability of a student's future. Runtime compatibility checks use the serialized pipeline and registered metadata. Real v0.2.0 artifact compatibility could not run here because its files are unavailable; synthetic pipeline compatibility is tested.

## 4. v0.3.0 implementation design

This is the implementation contract for v0.3.0. It does not change or retrain `student-outcome-v0.2.0`. The existing artifact, allowlist, prediction API, saved-factor field, and global-summary database field are the integration sources of truth. Implemented behavior and executed evidence are summarized in [the evaluation report](explainability_evaluation.md); real-artifact integration remains blocked while the local artifact is unavailable.

### 4.1 Explanation module responsibilities and flow

Create `src/ml/explain.py` with a small public interface that accepts a validated, one-row input and the already-resolved model context. It must not independently resolve the active model after prediction: a registry change between two resolutions could attach explanation values from one version to another. The preferred internal model context contains the registered version ID, fitted `Pipeline`, its fitted `preprocessor`, and fitted `classifier`.

1. Validate that the model version is the selected registered version and that the input contains exactly the model's allowlisted fields after `validate_feature_frame` selection. Reject missing or invalid required fields using the existing predictor error path.
2. Transform the row with `pipeline.named_steps["preprocessor"].transform(...)`; call the estimator in `pipeline.named_steps["classifier"]` for the three class probabilities.
3. Build/reuse a `shap.TreeExplainer` for that exact classifier with `model_output="raw"` and `feature_perturbation="tree_path_dependent"`. Select SHAP values for the class identified by `classifier.classes_` that matches the predicted class; never assume array position without checking class labels. The versioned background remains checksum-bound and validated for provenance, but tree-path-dependent SHAP does not use it as a feature-dependence sample.
4. Aggregate transformed-column SHAP values to the 26 original features; validate finite values and probability reconstruction; format all source-feature factors deterministically.
5. Return prediction and factors together through the existing `predict_student` result. The API already persists `explanation_factors` in the matching prediction row and has a read-only route that returns that stored list. If explanation validation fails, raise a clear model/explanation error so the API does not persist a prediction without its required v0.3.0 explanation.
6. Calculate the model-level global summary once per model version from the same tree-path-dependent explainer and evaluation cohort. For a future model row, the existing `model_versions.global_feature_summary_json` can store the summary at initial registration. For the already-registered v0.2.0 row, preserve registry immutability and store the derived summary as a checksum-bound, version-scoped companion JSON cache; do not rewrite the model artifact or mutate the registered model row. Expose it through a role-protected API and display its model version in the dashboard.

### 4.2 Input contract

The explainer receives a `pandas.DataFrame` with one row and exactly the v0.2.0 input schema after canonicalization. Values remain raw UCI feature values; preprocessing is performed only by the saved fitted pipeline. `student_id`, synthetic name, `Target`, `outcome`, predicted/override outcome, sensitive attributes, and second-semester fields are not explainer inputs.

| Group | Exact fields |
|---|---|
| Numeric (12) | `Application order`; `Previous qualification (grade)`; `Admission grade`; `Curricular units 1st sem (credited)`; `Curricular units 1st sem (enrolled)`; `Curricular units 1st sem (evaluations)`; `Curricular units 1st sem (approved)`; `Curricular units 1st sem (grade)`; `Curricular units 1st sem (without evaluations)`; `Unemployment rate`; `Inflation rate`; `GDP` |
| Categorical (7) | `Application mode`; `Course`; `Previous qualification`; `Mother's qualification`; `Father's qualification`; `Mother's occupation`; `Father's occupation` |
| Binary (7) | `Daytime/evening attendance`; `Displaced`; `Educational special needs`; `Debtor`; `Tuition fees up to date`; `Scholarship holder`; `International` |

Feature names and counts above must match `src/ml/preprocessing.py::FEATURE_COLUMNS` and the artifact metadata. All 26 values are numeric-coded in the source frame; categorical codes are categories, not ordered numeric magnitudes. Existing input validation rejects nonnumeric and nonfinite values and binary values outside 0/1. Missing individual values can reach the fitted imputers; missing required columns are rejected.

### 4.3 Individual output contract

The ML module's rich internal result should contain `model_version_id`, `predicted_outcome`, `probabilities` for exactly the three classes, `explanation` metadata, and `explanation_factors`. The API's persisted and returned `explanation_factors` remains a list of dictionaries, preserving the existing member-1 contract. Each factor has:

| Field | Type | Meaning |
|---|---|---|
| `feature_name` | string | Original allowlisted source feature name, never an encoded column name. |
| `feature_value` | string or number | Raw value from the exact prediction input; null is allowed only when the model's fitted imputer handled a missing value. |
| `contribution` | finite number | Signed SHAP probability contribution for the predicted class. Positive supports a higher model probability relative to baseline; negative supports lower. |
| `summary` | string | Plain-language association wording, not causal wording. |

For validation and auditability the rich explanation metadata records `explained_outcome`, `output_space="probability"`, `base_value`, `predicted_probability`, `reconstructed_probability`, `absolute_reconstruction_error`, and `background_id`. The API may store these alongside the factors in its JSON explanation object if the response model is updated, or retain them in an internal diagnostic/result field; the prediction class, probabilities, model version and existing factor-list shape must stay stable. Full attribution values for all 26 source features are used in reconstruction. The UI may show the top five by absolute contribution, with deterministic tie-break by `feature_name`; the backend keeps all 26 so a reader can inspect the complete additive explanation.

Example API explanation response (values are illustrative; they are not measured from the actual artifact):

```json
{
  "prediction_id": "7e794669-1b14-46ab-8c3c-c2b4f5136db4",
  "student_id": "STU0001",
  "model_version_id": "student-outcome-v0.2.0",
  "predicted_outcome": "Dropout",
  "generated_at": "2026-12-22T12:00:00+00:00",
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
    },
    {
      "feature_name": "Tuition fees up to date",
      "feature_value": 0,
      "contribution": 0.11,
      "summary": "Associated with a higher estimated Dropout probability in this model."
    },
    {
      "feature_name": "Curricular units 1st sem (enrolled)",
      "feature_value": 6,
      "contribution": -0.04,
      "summary": "Associated with a lower estimated Dropout probability in this model."
    }
  ]
}
```

The real `explanation_factors` array contains all 26 source features in deterministic descending absolute-contribution order; the three items above only illustrate field shape and wording. The current API explanation response includes prediction identity, outcome, time, version and factors. Extending it with the `explanation` metadata is a coordinated backend contract update, while preserving the existing factor fields and stored-history compatibility.

### 4.4 Transformed-to-source feature mapping

Use the fitted `ColumnTransformer.get_feature_names_out()` from the saved pipeline, not a separately reconstructed category list. With `verbose_feature_names_out=True`, names use transformer prefixes such as `numeric__Admission grade`, `categorical__Course_<category>`, and `binary__Debtor`. Build a mapping from each transformed name to exactly one original allowlisted column:

- `numeric__<name>` and `binary__<name>` map to the original suffix.
- `categorical__<name>_<encoded-category>` maps to the corresponding member of `CATEGORICAL_FEATURES`. Use fitted `OneHotEncoder` category metadata (or the fitted transformer output-name API) to avoid ambiguous string-prefix matching when feature names overlap.
- Fail closed if any transformed output name is unmapped, mapped twice, or maps to a forbidden field. Verify that every original feature has at least one transformed column.

For a source feature, its local signed attribution is the **sum** of SHAP values of all transformed columns mapped to it. For global importance, first sum transformed attributions per source feature for each row and class, then take the absolute value and average across rows. Do not sum absolute one-hot values for a feature because that discards cancellation and changes the stated source-feature attribution definition. Keep a separate class-wise ranking; define the overall ranking as the arithmetic mean of the three class-specific mean absolute values, so the three outcomes receive equal weight regardless of cohort prevalence.

### 4.5 Background dataset selection

Use 100 deterministic, unique rows drawn from the model's documented fitting cohort (the v0.2.0 train plus validation partitions; the final forest was refit on those 3,760 rows). Select with a fixed seed (`42`) from UCI dataset 697 after applying `validate_feature_frame` and the exact `FEATURE_COLUMNS` allowlist. Do not use test rows, target labels, student identifiers, sensitive attributes, second-semester values or application database records. Background rows are raw allowlisted rows; the same fitted preprocessor transforms them for SHAP.

The tree-path-dependent mode does not use an external background sample, but the existing 100-row companion artifact remains checksum-bound and validated for model/background provenance. Persist it next to the existing model artifact, with `background_id`, UCI dataset fingerprint, selected row indices/selection seed, feature schema, sample count and SHAP/scikit-learn versions. Reconstruct the documented split from the exact local UCI fingerprint if the background must be generated for this artifact; reject a changed source fingerprint. Do not alter or retrain the model artifact. If the companion background is missing or its checksum/schema is invalid, explanations are unavailable and no new estimate is persisted.

For the global summary, use a separate deterministic reference cohort of 664 held-out test features (same v0.2.0 split, no labels passed to the explainer) to describe average attribution over held-out examples. This cohort must be selected only after the model selection already recorded in v0.2.0; do not use its labels for SHAP values. If runtime/storage constraints require a smaller cohort, select 100 deterministic rows and record that choice. Use the identical cohort and model version when reproducing a summary. Tree-path-dependent SHAP uses the fitted trees' training-path distribution rather than an external background sample; correlated features can therefore still be divided or masked by the tree model.

### 4.6 Probability reconstruction rule

For predicted class `c`, define `p_c` from the saved forest's `predict_proba` after matching `classifier.classes_` to `Dropout`, `Enrolled`, and `Graduate`. Let `b_c` be SHAP's expected probability for class `c`; let `phi_jc` be the signed SHAP values grouped to each of the 26 original fields. Compute:

`reconstructed_c = b_c + sum(phi_jc)`

Accept only if all values are finite, `0 <= p_c <= 1`, and `abs(reconstructed_c - p_c) <= 1e-5` (absolute probability points; no relative tolerance). The same tolerance applies after source-feature aggregation. Also verify predicted outcome equals the highest class probability using the forest's tie behavior, and probabilities are finite, bounded, and sum to 1 within the existing API tolerance of 0.001. On failure, raise an explanation/model error; do not round before validation, do not publish factors, and do not store a prediction. Log technical diagnostics without student identifiers or raw feature values.

## 5. Output for global feature importance

Store one summary per model version. The database already has `model_versions.global_feature_summary_json` for summaries supplied at initial version registration. Since v0.2.0 is already registered and the registry treats versions as immutable, its new summary belongs in a companion JSON cache keyed by model version, model artifact SHA-256, and background/reference checksums. The API must reject a cache whose keys do not match the active artifact and explanation inputs. Proposed API shape:

```json
{
  "model_version_id": "student-outcome-v0.2.0",
  "method": "SHAP TreeExplainer",
  "output_space": "probability",
  "background_id": "student-outcome-v0.2.0-uci697-trainval-seed42-100-v1",
  "reference_cohort": {
    "source": "UCI dataset 697, v0.2.0 held-out test partition",
    "records": 664,
    "feature_schema": "v0.2.0-feature-allowlist",
    "dataset_sha256": "a1b1a6531bbb93a5c7fdf0093b47172776652a4ffb12342fb79655c85b74801b"
  },
  "aggregation": "mean absolute grouped SHAP attribution; overall is unweighted mean across classes",
  "generated_at": "2026-12-22T12:00:00+00:00",
  "features": [
    {
      "rank": 1,
      "feature_name": "Curricular units 1st sem (approved)",
      "mean_absolute_contribution": 0.083,
      "by_outcome": {
        "Dropout": 0.091,
        "Enrolled": 0.067,
        "Graduate": 0.091
      }
    },
    {
      "rank": 2,
      "feature_name": "Curricular units 1st sem (grade)",
      "mean_absolute_contribution": 0.071,
      "by_outcome": {
        "Dropout": 0.076,
        "Enrolled": 0.058,
        "Graduate": 0.079
      }
    }
  ]
}
```

Values are illustrative, not model results. The real response contains all 26 allowlisted source fields in descending overall `mean_absolute_contribution`; ties break by feature name. Each class value is the mean absolute grouped attribution for that class. These values are importance magnitudes in probability units, not percentages that must sum to 100 and not causal effects. The summary endpoint is read-only and accessible to signed-in Advisor and Administrator roles, matching model-information viewing. Include clear unavailable/error state if there is no summary for the active model version; do not serve a summary from an older version as if current.

## 6. Functional and non-functional acceptance criteria

### Functional

- **FA-1:** The explainer accepts only a one-row frame validated against the unchanged v0.2.0 allowlist and an explicit already-loaded model/version context.
- **FA-2:** For every successful prediction, return all three existing class probabilities and a complete 26-source-feature contribution list for the same model version, input row and predicted class.
- **FA-3:** Each factor has `feature_name`, `feature_value`, finite signed `contribution`, and non-causal advisor-readable `summary`; no transformed, sensitive, identity, target or second-semester feature is exposed.
- **FA-4:** Encoded columns map using fitted transformer metadata. Every output column maps exactly once; source grouping sums signed contributions.
- **FA-5:** Probability reconstruction passes the absolute `1e-5` tolerance before factors are returned or persisted. A mismatch or unsupported artifact produces a clear failure and no new prediction record.
- **FA-6:** The global summary is keyed to the exact model version and uses documented fixed background/reference provenance, all three class summaries, all 26 source fields, and deterministic ordering.
- **FA-7:** The API stores factors with the prediction, keeps `GET /predictions/{prediction_id}/explanation` read-only, returns the same factors from history, and offers protected global summary retrieval for Advisor and Administrator.
- **FA-8:** Dashboard shows local factors beside the matching estimate and model version, gives a plain-language non-causation note, and offers a separate version-labelled global summary. No automatic action is triggered by factors.

### Non-functional

- **NFA-1:** Prediction plus explanation remains within the existing five-second demo request target excluding startup/model load (NFR-03); global summary is precomputed/cached by model version and not recalculated on each dashboard render.
- **NFA-2:** Outputs are deterministic for fixed model, input, SHAP configuration, background, and software versions; record SHAP, sklearn, model and background versions/checksums.
- **NFA-3:** Failures are explicit and safe: invalid input maps to validation error; missing/incompatible model/background, SHAP errors, or reconstruction mismatch map to unavailable/failed prediction; no stale or partial estimate is represented as new.
- **NFA-4:** The UI uses accessible labels and displays factors as model associations. It states that factors do not establish cause, certainty, eligibility, or recommended intervention.
- **NFA-5:** Sensitive attributes are absent from explanation input/output. Documentation states that proxies and subgroup performance disparities may remain despite exclusion.

## 7. Testing strategy

1. **Schema/input unit tests:** exact 26-field allowlist, one-row requirement, missing/extra/forbidden columns, malformed and nonfinite values, binary validation, and imputed missing values; ensure input is routed through the saved preprocessor.
2. **Mapping unit tests:** use the fitted preprocessor's transformed names/categories to prove every output maps to one source feature, all one-hot columns group correctly, no fields are dropped or duplicated, and source-level signed attribution is the sum of encoded attributions.
3. **SHAP semantics tests:** use deterministic tiny supported tree fixtures plus a compatibility check against the real saved model when artifact is available. Check output array shape/class indexing against `classes_`, probability output space, finite values, expected class and reconstruction within `1e-5`; include a forced mismatch that must fail closed.
4. **Prediction consistency tests:** with a fixed input and active registered model, verify explanation generation leaves outcome and all three probabilities unchanged; verify model version is resolved once and the explanation has that version; verify explanation errors create no database prediction.
5. **Global summary tests:** verify fixed reference/background identity and checksum, no label/sensitive data enters explainer, 26 feature rows, each per-class magnitude and equal-class overall aggregation, descending deterministic ranking, and refusal to return stale-version summary.
6. **API/database tests:** Advisor/Admin permitted for summary and saved explanation; unauthenticated denied; missing prediction 404; saved factor list equals history list; prediction plus all factor metadata stored atomically; invalid/unavailable explanation leaves history unchanged.
7. **Dashboard tests/manual demo:** render factor values, direction, original feature names, student/model identity and decision-support/non-causation text; render global class-wise/overall summary with version; verify loading and unavailable states and keyboard/readable labels.
8. **Performance/reproducibility checks:** measure request with explanation under five seconds after model warmup; record global calculation time; repeat on fixed inputs and compare values within tolerance; verify recorded dependency and artifact/background checksums.

Do not substitute fabricated test SHAP values for a claim about the production artifact. Unit fixtures establish control-flow/schema behavior; a real-artifact integration check establishes actual compatibility. If local generated artifacts are unavailable, report that integration check as pending rather than recreating or retraining the artifact as part of this design task.

## 8. Integration responsibilities

| Layer / owner | Responsibility | Contract and handoff |
|---|---|---|
| **ML module — Member 2** | Implement `src/ml/explain.py`; own SHAP configuration, fixed companion background, transformed-column mapping, per-class global aggregation, schema/reconstruction validation, error types, and dependency/version documentation. Coordinate with the predictor so the loaded pipeline/version is resolved once. | Return original-feature factors and metadata tied to model version/class/probability. Do not access DB, emit HTTP responses, or render UI. No retraining/model mutation. |
| **Prediction adapter — ML/backend coordination** | `src/ml/predictor.py` combines raw validated feature row, one loaded model/version, probabilities, and explainer result. Keep prediction unchanged and make explainer failure prevent a partial saved estimate. | Stable result includes `model_version_id`, `predicted_outcome`, `probabilities`, `explanation_factors`, and explanation diagnostics. |
| **Backend API/database — Member 1/backend owner** | Preserve the existing list-of-dicts factor field and prediction-linked retrieval. Validate response contract; persist prediction/factors atomically; expose global summary from `model_versions.global_feature_summary_json`; enforce Advisor/Admin access; return clear errors and 404s. Coordinate optional explanation metadata fields with response models. | Individual response remains keyed by prediction ID/student/model/outcome/time. Global response includes model version, method, output space, cohort/background provenance, timestamp, ranking and class-wise values. API never recomputes a saved explanation. |
| **Dashboard — dashboard owner** | Extend API client and Streamlit components to show top five factors for a current estimate while retaining all factor records for history/detail. Add a global summary section/page that identifies active model version and distinguishes overall from class-specific ranks. | Render user-facing wording as association; retain decision-support notice; show accessible loading, unavailable and error states; no causal wording or automatic actions. |
| **Shared review** | Members 1 and 2 and dashboard owner agree on JSON field names, global-summary route, top-five view, persistence, and error semantics before code begins. A reviewer checks the SHAP background assumptions, class mapping and interpretation text. | Update tests, architecture/sequence/class diagrams, ML documentation and FR-20/21 traceability when implementation is accepted. |

The existing API stores factor lists on `predictions`, returns them in history, and reads explanations by prediction ID. v0.3.0 also exposes a latest saved student explanation route and a version/checksum-validated global summary route. The existing v0.2.0 model row is immutable, so global output is served from a version/checksum-bound companion JSON file. The dashboard currently displays predictions/probabilities but does not render explanation factors or global importance, and its API client has no global-summary method; dashboard presentation remains a separate integration task.

## 9. Advisor support and human oversight

Show explanations next to the estimate, class probabilities, model version, timestamp, and existing decision-support disclaimer. Suggested wording includes “associated with a higher/lower estimated probability for Dropout in this model” and “these factors describe the model's calculation, not causes.” Factors can help an advisor decide what context to review or what questions to ask a student. They must not initiate an intervention, determine support eligibility, label a student as certain to drop out, or replace advisor judgment and student context. The advisor remains responsible for any follow-up decision.

Do not present a feature contribution as a causal intervention target. For example, a negative association between approved first-semester units and the model's Dropout probability does not prove that changing the number of approved units will prevent dropout. The model learns statistical patterns in historical data. SHAP allocates model output across inputs; it does not identify counterfactual outcomes or eliminate confounding.

## 10. Sensitive attributes and bias limitations

The current model excludes gender, nationality, marital status, and age at enrollment, as specified by the repository's feature allowlist. That reduces direct use of those fields in prediction but does **not** establish fairness. Included variables such as course, prior qualification, tuition status, or academic performance can correlate with protected or disadvantaged groups and act as proxies. Group differences in feature distributions, historical access, label quality, and the model's errors may remain.

SHAP values explain the fitted model conditional on its inputs and attribution assumptions; they do not test disparate error rates or establish equal treatment. A global ranking can hide subgroup differences. The current v0.2.0 evaluation reports aggregate and class metrics, but not a subgroup fairness audit. Do not infer that an excluded field has no influence through correlated features. Any future fairness evaluation should be a separate, documented analysis with appropriate governance, subgroup sample sizes and uncertainty, and should not repurpose sensitive attributes as individual decision criteria.

The dataset contains historical records from a specific higher-education context and includes features measured at different academic times. The repository's intended landmark excludes second-semester fields, but UCI describes the source as containing enrollment-time and first-/second-semester information ([UCI dataset 697](https://archive.ics.uci.edu/dataset/697/predict+students+dropout+and+academic+success)). Data availability at the stated prediction time, cohort/institution shift, imbalanced classes, and the low held-out Enrolled recall limit the conclusions advisors should draw.

## References

1. Lundberg, S. M., & Lee, S.-I. (2017). “A Unified Approach to Interpreting Model Predictions.” *Advances in Neural Information Processing Systems 30*. [Proceedings paper](https://proceedings.neurips.cc/paper_files/paper/2017/hash/8a20a8621978632d76c43dfd28b67767-Abstract.html).
2. SHAP documentation. “`shap.TreeExplainer`.” [API reference](https://shap.readthedocs.io/en/stable/generated/shap.TreeExplainer.html).
3. scikit-learn documentation. “Permutation feature importance.” [User guide](https://scikit-learn.org/stable/modules/permutation_importance.html).
4. scikit-learn documentation. “`RandomForestClassifier`.” [API reference](https://scikit-learn.org/stable/modules/generated/sklearn.ensemble.RandomForestClassifier.html).
5. scikit-learn documentation. “`LogisticRegression`.” [API reference](https://scikit-learn.org/stable/modules/generated/sklearn.linear_model.LogisticRegression.html).
6. Realinho, V., Vieira Martins, M., Machado, J., & Baptista, L. (2021). “Predict Students' Dropout and Academic Success.” *UCI Machine Learning Repository*, dataset 697. [Dataset record](https://doi.org/10.24432/C5MC89).
