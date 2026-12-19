# v0.1.0 backend setup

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
.\\.venv\\Scripts\\python.exe -m src.scripts.inspect_uci_dataset
```

This fetches all 4,424 UCI records into memory through `ucimlrepo`, checks the feature/target data, and prints the class counts. It does not overwrite the demo database or save the raw dataset. Model-training code should call `load_uci_training_data()` from `src/ml/data_source.py`; keep the small sample CSV for quick demos and tests.
