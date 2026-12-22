# Verification status

## Automated tests

Install the development and test dependencies in the project virtual environment:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
```

Run the tracked test suite (the local `models/` directory may be unavailable in a checkout):

```powershell
.\.venv\Scripts\python.exe -m pytest tests -q
```

**Latest full-suite run:** 69 passed, 2 failed on 2026-12-22. The failures are the real v0.2.0 artifact integration tests, blocked because the local model metadata/artifacts are unavailable (`PermissionError` reading `models/student-outcome-v0.2.0/metadata.json`). Three dependency deprecation warnings were reported. See [v0.3.0 explainability evaluation](explainability_evaluation.md) for the exact command and details.

**Focused explainability run:** 8 passed on 2026-12-22 (`tests/test_explainability.py`). Synthetic fixtures cover individual and global contribution behavior, probability-space additivity with `1e-5` absolute tolerance, multiclass outputs, schema mapping, model consistency, errors and deterministic repetition. A deterministic TreeExplainer test double is used; real SHAP plus the saved v0.2.0 artifact/background integration remains unverified.

**Focused API/dashboard run:** 25 passed on 2026-12-22 (`tests/test_api.py tests/test_dashboard_frontend.py`), including a real-model prediction through the API, persisted history retrieval, role denial, model error handling, and the dashboard's authenticated history request.

The suite includes:

- `tests/test_api.py`: login validation, authentication, Advisor/Administrator permissions, logout, student search by ID and name, combined course/outcome filters, pagination, profile lookup, outcome summary, real-model prediction persistence, prediction history retrieval, invalid/unavailable-model handling, and explanation retrieval by prediction ID.
- `tests/test_security.py`: password hashes verify the original password and reject an incorrect password.
- `tests/test_load_dataset.py`: dataset validation, synthetic identities, repeat imports, and database import behavior.
- `tests/test_dashboard_frontend.py`: authenticated frontend API calls (including saved prediction history) and outcome chart data.
- `tests/test_preprocessing.py`: target/feature selection, leakage exclusions, missing-value preprocessing, unknown categories, invalid input, and deterministic stratified splits.
- `tests/test_evaluate.py`: fixed-order metric calculation, Dropout recall, validation reports, and machine-readable/SVG output generation.
- `tests/test_publish.py`: registry publishing, missing artifact, invalid/incomplete metadata, duplicate version rejection, and transaction rollback using temporary SQLite databases and synthetic artifact files.
- `tests/test_explainability.py`: synthetic student fixture tests for SHAP adapter contract, original-feature mapping, signed/ranked individual factors, same-model prediction consistency, multiclass global importance, exports, errors, additivity and reproducibility.

**Focused ML test run:** 10 passed on 2026-12-19 (`tests/test_preprocessing.py tests/test_evaluate.py`).

**Publishing test run:** 9 passed on 2026-12-19 (`python -m pytest -q tests/test_publish.py`).

API tests use a fresh temporary SQLite database per test and do not modify the local demo database.

## Backend manual checks

The following checks were previously performed in FastAPI's interactive page at `/docs`:

| Check | Observed result |
|---|---|
| Advisor signs in | Successful response |
| Advisor-only endpoint with Advisor account | Successful response |
| Administrator-only endpoint with Advisor account | 403 Forbidden |
| Authenticated student list before dataset load | 200 OK with an empty list |
| Sign-out | 204 No Content |
| Reuse the signed-out token at `/auth/me` | 401 Unauthorized |

These manual checks are separate from the automated tests above.
