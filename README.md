# SE-GP02: AI Student Success and Dropout-Risk Support System

## 1. Group Information

| Item | Details |
|---|---|
| Group number | 02 |
| Case-study title | AI Student Success and Dropout-Risk Support System |
| Course | Software Engineering (CS13477), Fall 2026 (Academic Year 2026/2027) |
| Instructor | Dr. Samer El Kababji |
| Repository | [SE-GP02 on GitHub](https://github.com/zeinalmajaly/SE-GP02) |

| Student name | Student ID |
|---|---|
| Zein Al-Majali | 20230185 |
| Randa Altajee | 20230391 |
| Ahmed Sabri | 20230018 |
| Nicole Ansara | 20230273 |

## 2. Project Overview

**System purpose.** A decision-support system that estimates a student's academic outcome (Dropout / Enrolled / Graduate) from enrollment and academic variables. Estimates are decision-support information only; they are not automatic decisions about students.

**Expected outcome.** A web dashboard for authorized users to:

- inspect synthetic/demo student records;
- obtain model-based outcome estimates and see a clear disclaimer;
- view explanatory factors and feature summaries;
- record and track support follow-up actions with an audit trail; and
- review cohort reports and model limitations.

**Data.** The project uses the UCI *Predict Students' Dropout and Academic Success* dataset for model development. The raw dataset is not committed to this repository. See [requirements](docs/requirements.md) for project data details.

## 3. Architecture and Diagrams

The proposed system components and their communication are described in [docs/architecture.md](docs/architecture.md). The editable C4 diagrams are draw.io files; open them with [diagrams.net](https://app.diagrams.net/).  Rendered images are in `uml/rendered/`([uml/rendered/](https://vscode.dev/github/zeinmajali/SE-GP02/blob/main/uml/rendered))

| Diagram | Description |
|---|---|
| [C4 Level 1: System Context](uml/c4_context.drawio) | System boundary, user roles, and the external public dataset source. |
| [C4 Level 2: Containers](uml/c4_container.drawio) | Dashboard, API, prediction service, database, model artifact store, and communication paths. |
| [Use case diagram](uml/rendered/use_case_diagram.png) | User-facing functions for Advisors and Administrators. [Editable source](uml/use_case.puml). |
| [Sequence diagrams](docs/sequence_diagrams.md) | 17 separate editable draw.io files, including the v0.3.0 prediction and explanation workflow. |
| [Explainability components](uml/explainability_component.drawio) | Editable v0.3.0 component diagram for SHAP, model/background versioning, API and persistence. |
| [Class diagram](uml/class_diagram.drawio) | Main domain classes and their relationships. |
| [Entity Relationship Diagram (ERD)](uml/erd.drawio) | Proposed database entities, keys, and relationships. |
| [Activity diagram](uml/rendered/activity_diagram.png) | Workflows such as generating predictions and recording support actions. [Editable source](uml/activity_diagram.puml). |

Other UML diagrams are maintained separately from the C4 draw.io diagrams.

## 4. Repository Structure

```text
README.md
docs/        Requirements, project description, architecture, plans, testing, and reports
uml/      Editable diagram sources; rendered/ holds exported images
src/ Application source, generated and maintained through Agentic AI
tests/ Unit, component, integration, and system tests
data/ README, small samples and configuration
prompts/ Markdown records of each agent task
config/ Configuration files
instructions/ Course project instructions
```

## 5. Incremental Development

The project is planned in five increments: student-data dashboard, prediction service, and explanations/follow-up/reporting. See [docs/incremental_development_plan.md](docs/incremental_development_plan.md) for details.

### v0.1.0 backend preview

The v0.1.0 backend setup, database schema, account creation, and API instructions are in [src/README.md](src/README.md). The backend provides authenticated sign-in/sign-out, student list/search/filter/profile, and outcome-summary endpoints. Dataset loading and the dashboard are also part of this increment.

### v0.3.0 explainability

The selected method is exact tree-path-dependent SHAP TreeExplainer for the registered v0.2.0 Random Forest pipeline. Individual factors explain the predicted-class probability and are stored with the matching prediction and model version. Offline global importance equally averages each class's mean absolute source-feature SHAP value. Both are decision-support information; they do not describe causal effects or make student decisions. See the [method comparison](docs/explainability_method_comparison.md), [architecture and workflows](docs/explainability_design.md), [API and run instructions](src/README.md#v030-explanation-api-endpoints), and [executed evaluation](docs/explainability_evaluation.md). The trained model and matching checksum-bound SHAP background must be available locally to run real artifact inference or generate global exports.

## 6. Contributions

| Member | Main responsibility | Commits |
|---|---|---|
| Zein Al-Majali | Create Repository, README, requirements, project description, prompts folder and data folder and reviewing others' work| `30` |
| Randa Altajee | use case description, use case diagram, sequence diagram and activity diagram | `13` |
| Ahmed Sabri | Architecture, C4 diagrams, class diagram, ERD, and v0.1.0 backend/database work | `19` |
| Nicole Ansara | incremental develpoment plan and traceability matrix  | `6` |

Commit count alone does not determine contribution quality. Members also review AI-generated output on a rotating basis; see [docs/ai_development_log.md](docs/ai_development_log.md).

## v0.2.0 – Integration and Automated Testing

### Testing Overview

The v0.2.0 increment includes automated integration testing
for the machine learning prediction service, FastAPI endpoints,
authentication and SQLite database persistence.

### Test Coverage

- Data preprocessing and feature validation.
- Machine learning model loading.
- Prediction API responses.
- Probability range and sum validation.
- Authentication and role-based authorization.
- Invalid and nonexistent student handling.
- Unavailable model handling.
- Prediction history and database persistence.
- Preservation of existing predictions after failed requests.

### Running Tests Locally

Install the required dependencies:

```bash
python -m pip install -r requirements-dev.txt
```

Run the integration tests:

```bash
python -m pytest tests/test_api.py tests/test_predictor.py tests/test_preprocessing.py -v
```

### Continuous Integration

GitHub Actions automatically executes the integration tests
when changes are pushed to the integration testing branch
or when pull requests target main or dev.

Workflow: [Integration Tests](.github/workflows/integration-tests.yml)

### Recorded Test Results

| Metric | Result |
|--------|--------|
| Total tests | 32 |
| Passed | 30 |
| Failed | 2 |
| Warnings | 4 |
| Pass rate | 93.75% |

Two real-model integration tests require further investigation
due to SHAP probability reconstruction and prediction service
availability errors.

Integration acceptance remains pending corrective action
and successful regression testing.

### Testing Documentation

- [Prediction Test Plan](docs/v0.2.0_prediction_test_plan.md)
- [Integration Test Report](docs/v0.2.0_integration_test_report.md)
- [Traceability Matrix](docs/traceability_matrix.md)
- [AI Development Log](docs/ai_development_log.md)
- [Prediction Sequence Diagram](uml/sequences/07_request_outcome_estimate.drawio)
- [GitHub Actions Test Results](https://github.com/zeinalmajaly/SE-GP02/actions/runs/51650236758)
