
# v0.1.0 verification status

## Backend manual checks

Ahmed ran the API locally and checked these results in the FastAPI interactive page at `/docs`:

| Check | Observed result |
|---|---|
| Advisor signs in | Successful response |
| Advisor-only endpoint with Advisor account | Successful response |
| Administrator-only endpoint with Advisor account | 403 Forbidden |
| Authenticated student list before dataset load | 200 OK with an empty list |
| Sign-out | 204 No Content |
| Reuse the signed-out token at `/auth/me` | 401 Unauthorized |

These manual checks were followed by automated unit, API and integration tests.
## Automated Testing – v0.1.0

Automated tests were added to verify authentication, role-based
access, student retrieval, filtering and the integration between
the API and database.

### Testing environment

- Python 3.11.18
- Pytest and pytest-cov
- FastAPI TestClient
- SQLite temporary database
- GitHub Actions (Ubuntu)

A temporary database was used for each API test to prevent
changes to the application's original data.

### Test cases added

| Test file | Description | Tests |
|---|---|---:|
| test_auth.py | Password hashing and verification | 6 |
| test_permissions.py | Advisor and Administrator permissions | 6 |
| test_students.py | Search, filtering, pagination and profiles | 11 |
| test_integration.py | Login, student retrieval, dashboard and logout | 5 |
| Total | | 28 |

### Test execution results

The complete test suite was executed through GitHub Actions,
including the existing dataset and frontend tests.

| Metric | Result |
|---|---:|
| Total tests | 48 |
| Passed | 48 |
| Failed | 0 |
| Pass rate | 100% |
| Code coverage | 83% |
| Execution time | 6.53 seconds |
| Warnings | 4 |

### Code coverage

| Module | Coverage |
|---|---:|
| API | 98% |
| Authentication | 88% |
| Database | 100% |
| Dashboard API client | 83% |
| Dashboard components | 67% |
| Dataset loader | 87% |
| User creation script | 0% |

### Integration testing

The integration test verified that an Advisor could log in,
retrieve student records, search for a student, view the
student profile, retrieve dashboard statistics and log out.

The test also confirmed that the authentication token was
rejected after logout.

### Issues encountered

The first GitHub Actions run failed because requirements-dev.txt
was located inside the tests folder. Moving the file to the
project root resolved the issue.

Four deprecation warnings were reported during testing.
They did not affect the test results.

### Remaining improvements

- Add automated tests for the user creation script.
- Increase dashboard component coverage.
- Verify the full Streamlit interface against the running API.
- Review deprecated FastAPI and Starlette features.

### Testing evidence

- GitHub Actions workflow: Automated Tests
- Successful run: #2
- Commit: 67b9d4b
- Branch: test/integration-validation-v01
