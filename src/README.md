# Backend setup and API

This part creates the SQLite users/students tables and a small FastAPI sign-in API. It uses only synthetic/demo accounts and records.

## 1. Install Python packages

From the project folder in VS Code's terminal:

```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

These commands call the project's Python directly, so PowerShell script activation is not needed.

## 2. Create a demo user

```powershell
.\.venv\Scripts\python.exe -m src.scripts.create_user --email advisor@example.test --name "Demo Advisor" --role Advisor
```

The script asks for the password without displaying it. Repeat with `--role Administrator` to create the administrator account. The password is stored as a salted PBKDF2 hash, never as plain text.

## 3. Start and view the API

```powershell
.\.venv\Scripts\python.exe -m uvicorn src.api.main:app --reload
```

Open `http://127.0.0.1:8000/docs` for the interactive API page. Sign in at `POST /auth/login`, then use its bearer token for `/auth/me`, `/auth/logout`, `/students`, and `/dashboard/outcomes`. The app database is created at `data/processed/app.db`; it is a local file and should not be committed.

## Database tables

- `users`: email, display name, salted password hash, role, active flag.
- `students`: synthetic student ID/name, course, actual dataset outcome, and remaining source fields stored as JSON for the profile and loader to use.
- `sessions`: only a hash of each temporary bearer token and its expiration time.
- `model_versions`: version, artifact path, and evaluation/limitations metadata for a published model.
- `predictions`: saved outcome, class probabilities, model version, generation time, explanations, and later decision fields.
- `audit_events`: append-only application events, including prediction requests.

## Prediction history (v0.2.0 backend work)

Signed-in Advisors and Administrators can retrieve a student's saved prediction history from `GET /students/{student_id}/predictions`. The Student Prediction dashboard loads that saved history for the selected student. Advisors request a new estimate using `POST /students/{student_id}/predictions`. The API reads that student's stored feature data, calls the model adapter in `src/ml/predictor.py`, checks the model version and all three probabilities, saves the result, and writes an audit event. If no usable evaluated model is registered in the local database, the request returns `503 Service Unavailable` and saves nothing; it never returns a placeholder estimate. Register the checked-in model artifact locally with the publish command documented below. The adapter contract expects `model_version_id`, `predicted_outcome`, `probabilities` (`Dropout`, `Enrolled`, `Graduate`), and optional `explanation_factors`.

## Individual explanation retrieval (v0.3.0 backend)

An estimate's `explanation_factors` are saved with that prediction. The student history endpoint returns them beside each prediction. Signed-in Advisors and Administrators can also request one prediction's explanation using `GET /predictions/{prediction_id}/explanation`; the response includes the prediction ID, student ID, model version, predicted outcome, generation time, predicted-class probability, method, and stored factors. This endpoint reads the saved explanation and does not recompute it. The v0.3.0 predictor returns ranked SHAP TreeExplainer factors with original allowlisted feature names, raw values, signed contributions and direction. Call `predict_student(features, student_id="STU0001")` from Python for an individual result. Install SHAP and provide the matching 100-row background companion under `models/<model_version_id>/explainability/`; its metadata must bind it to the model checksum and feature schema. Missing/incompatible artifacts or reconstruction error above `5e-5` prevent a new prediction from being saved. The response is scoped to the selected saved prediction so an explanation cannot be accidentally attached to another history item.

The `predict_student` call returns the prediction and explanation together. It does not make a new student record or use an identity as a model feature. Use a synthetic ID in local examples. The global CLI command and its output directory are documented in [`docs/ml_documentation.md` §9.2](../docs/ml_documentation.md#92-global-shap-feature-importance). Both workflows require the exact registered model artifact; individual prediction also requires its checksum-matched background companion.

### v0.3.0 explanation API endpoints

All endpoints below require `Authorization: Bearer <access_token>`. Advisors and Administrators may read explanations and global importance. Existing prediction creation remains `POST /students/{student_id}/predictions`; it still owns model inference and persists the result and explanation together.

#### Latest saved individual explanation

```http
GET /students/STU0001/explanation
```

This is a read-only lookup of the latest saved prediction and does not issue another prediction. An unknown student or a student with no saved prediction returns 404. If the saved prediction has no factor data, the endpoint returns 503.

```json
{
  "student_id": "STU0001",
  "prediction_id": "7e794669-1b14-46ab-8c3c-c2b4f5136db4",
  "predicted_class": "Dropout",
  "prediction_probability": 0.72,
  "probabilities": {"Dropout": 0.72, "Enrolled": 0.18, "Graduate": 0.10},
  "model_version_id": "student-outcome-v0.2.0",
  "explanation_method": "SHAP TreeExplainer",
  "generated_at": "2026-12-22T12:00:00+00:00",
  "explanation_factors": [
    {
      "feature_name": "Curricular units 1st sem (approved)",
      "feature_value": 1,
      "contribution": 0.18,
      "contribution_direction": "increases",
      "explanation_method": "SHAP TreeExplainer",
      "summary": "Associated with a higher estimated Dropout probability in this model; this is not a causal effect."
    }
  ]
}
```

#### Global feature importance for one model version

```http
GET /models/student-outcome-v0.2.0/feature-importance
```

The API reads the generated `global_feature_importance.json` under the registered artifact's `explainability/results` directory and verifies model version and artifact checksum. It does not calculate SHAP values during an HTTP request. An unknown model version returns 404; missing artifact/metadata/output or a checksum/version mismatch returns 503.

```json
{
  "model_version_id": "student-outcome-v0.2.0",
  "model_artifact_sha256": "<64-character checksum>",
  "method": "SHAP TreeExplainer",
  "output_space": "probability",
  "class_order": ["Dropout", "Enrolled", "Graduate"],
  "aggregation": "For each class: mean absolute value across rows after signed transformed-column SHAP values are summed to each original input feature. Overall: equal arithmetic mean of the three class-specific means.",
  "background_id": "student-outcome-v0.2.0-uci697-trainval-seed42-100-v1",
  "evaluation_dataset": {"uci_dataset_id": 697, "records": 664, "random_seed": 42},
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

Values in examples are illustrative. Global values are cohort-level model importance, not causal effects or student-level recommendations. No database schema change is needed: the individual endpoint reads existing prediction rows, and global importance is read from the versioned JSON export.

## v0.4.0 follow-up and decision APIs

Signed-in Advisors can create and update follow-ups. Signed-in Advisors and Administrators can view a student's follow-up history; Administrator updates are denied.

```http
POST /students/STU0001/follow-ups
PATCH /follow-ups/{action_id}
GET /students/STU0001/follow-ups
```

Create a follow-up with an active assignee user ID, action type, initial note, and ISO `YYYY-MM-DD` due date. A prediction link is optional and must belong to the same student. Creation starts at `Open`; status updates must follow `Open -> In progress -> Resolved -> Closed`. A request may add a note, change status, or do both. Invalid transitions and updates to a closed action are rejected without changing the saved action.

The response contains the current action and append-only `history` entries. Creation, status changes, and note additions are retained; creation and updates also write audit events.

Advisors can also record a human decision on an existing prediction:

```http
POST /predictions/{prediction_id}/accept
POST /predictions/{prediction_id}/override
POST /predictions/{prediction_id}/dismiss
```

Each prediction can receive one review. Acceptance records the original class as `human_reviewed_outcome`; an override requires a nonblank reason and one of `Dropout`, `Enrolled`, or `Graduate`; dismissal requires a nonblank reason and has no human-reviewed outcome. A repeated review returns 409. The original class, probabilities, model version, prediction ID, timestamp, and explanation remain immutable. Review data is stored separately in `prediction_reviews`, returned in prediction history as a nested `review`, and paired transactionally with an audit event. Legacy `decision_status`, `override_outcome`, `decision_reason`, and `decision_at` response fields are derived compatibility values.

Existing legacy Overridden and Dismissed rows are migrated into `prediction_reviews` during database initialization. The original prediction fields are not rewritten. Follow-up create/update operations only modify follow-up records and their append-only status history; a prediction link remains an immutable ID reference.

On the Student Prediction page, Advisors can select a saved prediction, see the original model class/probabilities alongside the separate review action and human-reviewed outcome, and accept, override, or dismiss a pending prediction. Advisors can create follow-up actions, append notes, and advance statuses through the allowed sequence. Advisors and Administrators can view follow-up status/history.

## Load student records

Download UCI's `data.csv` from the link in [data/README.md](../data/README.md) and save it as `data/raw/data.csv`. Then run:

```powershell
.\.venv\Scripts\python.exe -m src.scripts.load_dataset
```

The loader detects the delimiter, validates required columns and values, and rejects empty data, missing values, duplicate source rows, invalid types, or unknown outcomes. It inserts records in one transaction with deterministic IDs (`STU0001`, ...) and names (`Student 0001`, ...). Source predictors are stored in `features_json`, `Target` is stored as `outcome`, and reruns skip matching existing records or IDs. The summary reports source/import/skip counts, missing and duplicate counts, and target distribution.

For the checked-in small CSV sample:

```powershell
.\.venv\Scripts\python.exe -m src.scripts.load_dataset --input data/sample/sample_students.csv
```

The sample is intended for a quick local demo and has raw UCI feature columns; synthetic IDs and names are generated during import. Neither the downloaded source file nor the local SQLite database should be committed.

## Fetch the full dataset for model work

Install the requirements, then run:

```powershell
.\.venv\Scripts\python.exe -m src.scripts.inspect_uci_dataset
```

This fetches all 4,424 UCI records into memory through `ucimlrepo`, checks the feature/target data, and prints the class counts. It does not overwrite the demo database or save the raw dataset. Train and evaluate with `python -m src.ml.train`. By default, the command reads and validates `data/raw/data.csv`, compares Logistic Regression and Random Forest on stratified validation data, evaluates the selected pipeline on the untouched test partition, then writes `models/student-outcome-v0.2.0/model.joblib` and `metadata.json`. Run `python -m src.ml.evaluate` to produce validation comparisons, final held-out test results, JSON/CSV reports, and SVG visualizations under `models/student-outcome-v0.2.0/evaluation/`. After review, publish with `python -m src.ml.publish --metadata models/student-outcome-v0.2.0/metadata.json`; it inserts into the existing SQLite `model_versions` table and rejects duplicate versions. Set `UCI_DATASET_PATH` or pass `--input PATH` for another local CSV. Existing version directories cannot be overwritten. Keep the small sample CSV for quick demos and tests.

The prediction service loads the most recently published model registry row by `published_at`, with `model_version_id` as deterministic tie-breaker. It verifies the adjacent metadata version, feature/outcome schema, and artifact SHA-256 before loading the trusted joblib pipeline. Predictions retain the selected version ID and actual model probabilities.
