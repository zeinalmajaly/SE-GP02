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

An estimate's `explanation_factors` are saved with that prediction. The student history endpoint returns them beside each prediction. Signed-in Advisors and Administrators can also request one prediction's explanation using `GET /predictions/{prediction_id}/explanation`; the response includes the prediction ID, student ID, model version, predicted outcome, generation time, and stored factors. This endpoint reads the saved explanation and does not recompute it. Predictions without factors return an empty list until the v0.3.0 ML explainer is connected. The response is scoped to the selected saved prediction so an explanation cannot be accidentally attached to another history item.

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
