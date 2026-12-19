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
| Randa Altaji | 20230391 |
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
| [Sequence diagrams](docs/sequence_diagrams.md) | 16 separate editable draw.io files: one per use case and one for the follow-up activity workflow. |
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

## 6. Contributions

| Member | Main responsibility | Commits |
|---|---|---|
| Zein Al-Majali | Create Repository, README, requirements, project description, prompts folder and data folder and reviewing others' work| `30` |
| Randa Altaji | Use case descriptions, use case diagram, sequence diagram, activity diagram, automated testing, API integration testing, GitHub Actions and testing documentation | `13` |
| Ahmed Sabri | Architecture, C4 diagrams, class diagram, ERD, and v0.1.0 backend/database work | `19` |
| Nicole Ansara | incremental develpoment plan and traceability matrix  | `6` |

Commit count alone does not determine contribution quality. Members also review AI-generated output on a rotating basis; see [docs/ai_development_log.md](docs/ai_development_log.md).

## 7. Automated Testing

The project uses pytest to test authentication, role-based
permissions, student records, dataset loading and API integration.

### Running the tests

From the project root, install the required dependencies:

```bash
python -m pip install -r requirements-dev.txt
```

Run all tests:

```bash
python -m pytest tests/ -v
```

Run tests with code coverage:

```bash
python -m pytest tests/ -v --cov=src --cov-report=term-missing
```

### Testing results (v0.1.0)

| Metric | Result |
|---|---:|
| Tests passed | 48 |
| Tests failed | 0 |
| Code coverage | 83% |

Automated tests are also executed through GitHub Actions on
configured branch pushes and pull requests targeting main or dev.

Detailed results are available in [Testing Report](docs/testing.md).
