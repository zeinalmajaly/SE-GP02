# v0.1.0 backend setup (Member 1)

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

The dataset loading script is a separate v0.1.0 task. It should insert synthetic identities and keep the raw UCI dataset out of Git.
