# v0.3.0 Explainability Evaluation

## Scope and execution

Tests use synthetic student identifiers and synthetic, fitted scikit-learn pipeline/model fixtures. A deterministic TreeExplainer stand-in validates the module's contracts and arithmetic. Separate predictor and API integration tests open the published v0.2.0 artifact and matching checksum-bound background, so the current SHAP 0.54.1 runtime behavior and real-model additivity are also exercised.

Commands executed on 2026-12-25:

- `\.venv\Scripts\python.exe -m pytest tests/test_explainability.py tests/test_predictor.py::test_registered_project_artifact_returns_real_model_probabilities tests/test_api.py::test_prediction_api_runs_published_model_and_persists_real_result -q` — **10 passed**.
- `\.venv\Scripts\python.exe -m pytest -q` — **76 passed, 4 warnings**.

The real-model integration tests now pass with the exact tree-path-dependent SHAP configuration.

## Test cases and results

| Case | Test and expected result | Actual result | Status |
|---|---|---|---|
| Valid individual explanation | A synthetic student input generates a structured explanation with predicted class, probability, model version, method and feature values/contributions. | Returned the expected structured response from the fixture. | PASS |
| Correct predicted class | Explanation class matches the selected class returned by the same fitted pipeline/model. | Class and class probability matched the model prediction. | PASS |
| Model version | Result reports the loaded model context's version. | Fixture version was preserved. | PASS |
| Feature names and pipeline alignment | Factors use original allowlisted names and values after mapping from transformed columns. | Names matched the allowlist; preprocessing pipeline compatibility was exercised. | PASS |
| Contribution ranking and direction | Factors are ordered by absolute contribution; sign determines increase/decrease for selected class. | Ordering and directions matched expected values. | PASS |
| Additivity on correct output scale | Base value plus grouped feature contributions reconstructs the selected class output on the configured probability scale within `RECONSTRUCTION_ATOL` (`5e-5`). | Synthetic fixture and real published-model inference reconstructed within tolerance. | PASS |
| Invalid or missing input | Invalid student identifier and incomplete feature inputs raise the documented input error. | Both invalid-input paths were rejected. | PASS |
| Unavailable model/background | Missing model context and unavailable or incompatible explanation background fail clearly without returning fabricated factors. | Expected errors were raised. | PASS |
| Multiclass explanation | Class-specific explanation and probability handling support Dropout, Enrolled and Graduate. | Class-specific result was checked; the global fixture covered all three classes. | PASS |
| Prediction/explanation consistency | Prediction and explanation use the same model context and selected class. | The predictor fixture returned matching version, class and probability. | PASS |
| Global importance | Mean absolute contributions are aggregated per class and equally across classes, ranked, reproducible, and exported in JSON/CSV/SVG formats. | Ranking, class values, equal-class aggregation, deterministic repeat and export outputs matched expectations. | PASS |
| Existing model artifact integration | Real registered v0.2.0 model can be loaded for existing API/predictor integration tests. | Published-model predictor and API tests passed with real SHAP inference and persisted factors. | PASS |

The eight focused tests are in `tests/test_explainability.py`. The global importance API validation is in `tests/test_api.py::test_global_feature_importance_endpoint_returns_versioned_summary` and passed in the full run.

## Full-suite results

The repository test run completed with **76 passed**. The four warnings were framework deprecations concerning FastAPI startup events and an HTTP status constant.

## Limitations

- The focused synthetic tests use a deterministic TreeExplainer stand-in; real SHAP behavior is separately verified by the predictor/API integration tests.
- Tree-path-dependent raw SHAP values are used because the interventional probability mode produced a 0.004919 probability additivity mismatch with SHAP 0.54.1 for this fitted forest.
- The companion background remains checksum-bound and validated for provenance, but tree-path-dependent SHAP does not consume it as a feature-dependence sample.
- Equal-class mean absolute SHAP importance is a descriptive global summary. It does not show an individual student's reason, establish causation, or assess fairness. Correlated features can share or shift attribution, and sensitive-attribute exclusion alone does not eliminate proxy effects or bias.
- Reproducibility was checked for deterministic synthetic fixtures. The real explanation workflow can also depend on the saved background sample, artifact, library versions and numerical implementation.
