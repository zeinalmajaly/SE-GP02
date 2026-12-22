# v0.3.0 Explainability Evaluation

## Scope and execution

Tests use synthetic student identifiers and synthetic, fitted scikit-learn pipeline/model fixtures. The test suite does not open or modify the v0.2.0 production artifact. SHAP's `TreeExplainer` boundary is represented by a deterministic probability-space test double, so these tests validate the module's contracts and arithmetic without asserting runtime behavior of the SHAP package or the unavailable trained artifact.

Commands executed on 2026-12-22:

- `\.venv\Scripts\python.exe -m pytest tests/test_explainability.py -q --tb=short` — **8 passed in 3.64s**.
- `\.venv\Scripts\python.exe -m pytest tests -q --tb=short` — **69 passed, 2 failed, 3 warnings in 26.16s**.

The global importance API fixture was corrected to supply the complete v0.2.0 feature allowlist. The two remaining full-suite failures attempt to read `models/student-outcome-v0.2.0/metadata.json`, which is locally unavailable (permission denied; model directory files are marked deleted in the worktree). They are pre-existing real-artifact integration tests in `tests/test_api.py` and `tests/test_predictor.py`; no artifacts were restored or regenerated.

## Test cases and results

| Case | Test and expected result | Actual result | Status |
|---|---|---|---|
| Valid individual explanation | A synthetic student input generates a structured explanation with predicted class, probability, model version, method and feature values/contributions. | Returned the expected structured response from the fixture. | PASS |
| Correct predicted class | Explanation class matches the selected class returned by the same fitted pipeline/model. | Class and class probability matched the model prediction. | PASS |
| Model version | Result reports the loaded model context's version. | Fixture version was preserved. | PASS |
| Feature names and pipeline alignment | Factors use original allowlisted names and values after mapping from transformed columns. | Names matched the allowlist; preprocessing pipeline compatibility was exercised. | PASS |
| Contribution ranking and direction | Factors are ordered by absolute contribution; sign determines increase/decrease for selected class. | Ordering and directions matched expected values. | PASS |
| Additivity on correct output scale | Base value plus grouped feature contributions reconstructs the selected class output on the configured probability scale within `RECONSTRUCTION_ATOL` (`1e-5`). | Probability-space fixture reconstructed within tolerance. | PASS |
| Invalid or missing input | Invalid student identifier and incomplete feature inputs raise the documented input error. | Both invalid-input paths were rejected. | PASS |
| Unavailable model/background | Missing model context and unavailable or incompatible explanation background fail clearly without returning fabricated factors. | Expected errors were raised. | PASS |
| Multiclass explanation | Class-specific explanation and probability handling support Dropout, Enrolled and Graduate. | Class-specific result was checked; the global fixture covered all three classes. | PASS |
| Prediction/explanation consistency | Prediction and explanation use the same model context and selected class. | The predictor fixture returned matching version, class and probability. | PASS |
| Global importance | Mean absolute contributions are aggregated per class and equally across classes, ranked, reproducible, and exported in JSON/CSV/SVG formats. | Ranking, class values, equal-class aggregation, deterministic repeat and export outputs matched expectations. | PASS |
| Existing model artifact integration | Real registered v0.2.0 model can be loaded for existing API/predictor integration tests. | Both real-artifact tests failed before inference because local metadata access raised `PermissionError`. | BLOCKED |

The eight focused tests are in `tests/test_explainability.py`. The global importance API validation is in `tests/test_api.py::test_global_feature_importance_endpoint_returns_versioned_summary` and passed in the full run.

## Full-suite results

The repository test run completed with **69 passed and 2 failed**. Both failures are blocked by the unavailable local v0.2.0 metadata/model files, not by an assertion mismatch in the explainability fixture tests. The three warnings were framework deprecations concerning FastAPI startup events and an HTTP status constant.

## Limitations

- The real trained artifact and its matching background data were unavailable, so actual artifact loading and real model/SHAP integration remain unverified.
- SHAP itself was not invoked in the focused tests. The deterministic TreeExplainer stand-in models the declared probability-output contract; it cannot validate SHAP-version-specific output shapes, numerical behavior or feature ordering.
- Additivity was tested in probability space because the fixture explicitly configures that output. For a real explainer, the output scale must be read from its configuration; raw-margin/log-odds SHAP values must not be compared directly to probabilities.
- Equal-class mean absolute SHAP importance is a descriptive global summary. It does not show an individual student's reason, establish causation, or assess fairness. Correlated features can share or shift attribution, and sensitive-attribute exclusion alone does not eliminate proxy effects or bias.
- Reproducibility was checked for deterministic synthetic fixtures. The real explanation workflow can also depend on the saved background sample, artifact, library versions and numerical implementation.
