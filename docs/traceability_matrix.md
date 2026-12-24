# Traceability Matrix
 
Structure follows `docs/requirements.md` exactly: the same section grouping (5.1 to 5.5 and 6), the same requirement IDs in the same order, and the requirement title and description copied verbatim. The trace columns follow the course instructions (section 3.4): requirement, use case / design element, increment / version, implementation module(s), test(s), and status. Version and requirement links come from `docs/incremental_development_plan.md`.
 
**Status values.** *Implemented; tests pass*: implementation exists and the listed automated tests passed in the latest full run recorded in `docs/testing.md`. *Partially implemented*: only the explicitly stated subset is implemented and tested. *Planned*: implementation or verification has not yet been completed. Items marked "(planned)" in the design column do not exist yet. Test entries name real test files or functions where available.
 
## 5. Functional Requirements
 
### 5.1 Access, Data, and Records
 
| Requirement ID | Requirement | Description | Use Case / Design Element | Increment / Version | Implementation Module(s) | Test(s) | Status |
|---|---|---|---|---|---|---|---|
| FR-01 | User sign-in | The system shall require a user to sign in with credentials before accessing student records, predictions, follow-up actions, or reports. | `uml/use_case.puml` (Sign in and sign out); `docs/use_cases.md` (Actors); `uml/class_diagram.drawio` (User.signIn); `uml/erd.drawio` (USER); `docs/architecture.md` §4.2 | v0.1.0-design → v0.1.0 | `src/api`, `src/db` | `tests/test_api.py::test_login_rejects_wrong_password_and_malformed_email`; `tests/test_api.py::test_student_list_requires_sign_in`; `tests/test_security.py::test_password_hash_verifies_only_the_original_password` | Implemented; tests pass |
| FR-02 | Role-based access | The system shall provide the roles Advisor and Administrator and restrict functions as defined in the role permissions table. | `docs/requirements.md` §4 (role permissions); `uml/use_case.puml` (actor-to-use-case links); `uml/class_diagram.drawio` (UserRole enum); `uml/erd.drawio` (USER.role); `uml/sequences/01_sign_in_sign_out.drawio`; `uml/sequences/07_request_outcome_estimate.drawio` (role check); `docs/use_cases.md` | v0.1.0-design → v0.1.0 | `src/api`, `src/db` | `tests/test_api.py::test_advisor_and_administrator_role_permissions` | Implemented; tests pass |
| FR-03 | Sign-out | The system shall allow a signed-in user to sign out and end the session. | `uml/use_case.puml` (Sign in and sign out); `uml/class_diagram.drawio` (User.signOut); `docs/use_cases.md` (Actors) | v0.1.0-design → v0.1.0 | `src/api`, `src/dashboard` | `tests/test_api.py::test_logout_invalidates_the_session` | Implemented; tests pass |
| FR-04 | Documented dataset and synthetic identities | The system shall provide a documented script that loads the UCI dataset into the database and assigns each record a synthetic student ID and name. | `uml/c4_container.drawio` (Data Loading Script, UCI Dataset); `uml/erd.drawio` (STUDENT_RECORD); `uml/class_diagram.drawio` (StudentRecord); `docs/architecture.md` §4.3, §4.5 | v0.1.0-design → v0.1.0 | `src/scripts/load_dataset.py`, `src/db`; script documentation (README / docs) | `tests/test_load_dataset.py::test_synthetic_identities_are_unique_deterministic_and_do_not_modify_source`; `tests/test_load_dataset.py::test_import_maps_all_features_and_repeat_import_is_idempotent` | Implemented; tests pass |
| FR-05 | Student list | The system shall display a paginated list of student records. | `uml/use_case.puml` (Search and view student records); `docs/use_cases.md` (Review Student Records and Dashboard Analytics); `docs/architecture.md` §5.2 | v0.1.0-design → v0.1.0 | `src/api`, `src/dashboard` | `tests/test_api.py::test_student_pagination_and_invalid_parameters` | Implemented; tests pass |
| FR-06 | Search students | The system shall allow a user to search students by student ID or name. | `uml/use_case.puml` (Search and view student records); `docs/use_cases.md` (Review Student Records, step 2) | v0.1.0-design → v0.1.0 | `src/api`, `src/dashboard` | `tests/test_api.py::test_student_search_matches_id_and_name` | Implemented; tests pass |
| FR-07 | Filter students | The system shall allow a user to filter students by course, enrollment attributes, and outcome. The latest predicted outcome shall be added as a filter once predictions exist. | `uml/use_case.puml` (Search and view student records); `docs/use_cases.md` (step 2); `uml/erd.drawio` (PREDICTION.predicted_outcome, for the latest-outcome filter) | v0.1.0-design → v0.1.0 (course, enrollment, outcome filters); v0.2.0 (latest predicted outcome filter) | `src/api`, `src/dashboard` | `tests/test_api.py::test_student_filters_can_be_combined` covers course and actual outcome; enrollment-attribute and predicted-outcome filters remain to be verified/implemented | Partially implemented; course/outcome filter test passes |
| FR-08 | Student profile | The system shall display a selected student's enrollment, academic, and demographic information. | `uml/class_diagram.drawio` (StudentRecord.getProfile); `uml/erd.drawio` (STUDENT_RECORD); `docs/use_cases.md` (step 3) | v0.1.0-design → v0.1.0 | `src/api`, `src/dashboard`, `src/db` | `tests/test_api.py::test_student_profile_and_outcome_summary` | Implemented; API tests pass; dashboard demo reviewed separately |
| FR-09 | Dashboard analytics | The system shall display summary statistics and charts of student outcomes (and risk levels once predictions exist). | `uml/use_case.puml` (View dashboard analytics); `docs/use_cases.md` (step 1); risk-level definition in `docs/ml_documentation.md` (planned) | v0.1.0-design → v0.1.0 (outcome charts); v0.2.0 (risk levels once predictions exist) | `src/dashboard`, `src/api` | `tests/test_api.py::test_student_profile_and_outcome_summary`; `tests/test_dashboard_frontend.py::test_outcome_charts_use_real_counts_and_show_percentages` | Implemented; outcome counts/charts tested; prediction risk levels remain planned |
| FR-10 | Input validation | The system shall validate user input and reject invalid or incomplete data with a clear message. | `uml/sequences/03_search_view_student_records.drawio`; `uml/sequences/07_request_outcome_estimate.drawio` (validation error); `docs/architecture.md` §8 (validate before prediction) | v0.1.0-design → v0.1.0 | `src/api` (validation) | `tests/test_api.py::test_login_rejects_wrong_password_and_malformed_email`; `tests/test_api.py::test_student_pagination_and_invalid_parameters` | Implemented; tested for API inputs covered above |
 
### 5.2 Prediction Service
 
| Requirement ID | Requirement | Description | Use Case / Design Element | Increment / Version | Implementation Module(s) | Test(s) | Status |
|---|---|---|---|---|---|---|---|
| FR-11 | Train and evaluate model | The system shall provide a reproducible way for the project team to train and evaluate a model on the UCI dataset, reporting at least macro-F1, per-class recall, and a confusion matrix. | `uml/c4_container.drawio` (Model Training Pipeline); `uml/erd.drawio` (MODEL_VERSION metrics and provenance); `uml/class_diagram.drawio` (ModelVersion); `docs/ml_documentation.md` §§3–8; `docs/model_evaluation.md` | v0.2.0-design → v0.2.0-model | `src/ml/preprocessing.py`, `src/ml/train.py`, `src/ml/evaluate.py` | Recorded comparison, classification reports and confusion matrices; `tests/test_preprocessing.py`; `tests/test_evaluate.py` (10 focused ML tests pass) | Training and evaluation implemented; local run completed |
| FR-12 | Publish model version | The system shall allow the team to publish a versioned model file for use by the prediction service. | `uml/c4_container.drawio` (Model Artifact Store); `uml/erd.drawio` (MODEL_VERSION artifact, checksum, provenance); `docs/ml_documentation.md` §8; `docs/model_evaluation.md` | v0.2.0-design → v0.2.0-model | `src/ml/publish.py`, `src/ml/train.py`, `models/`, `src/db/predictions.py` | `tests/test_publish.py`; `tests/test_predictor.py::test_registered_project_artifact_returns_real_model_probabilities` | Publisher, local registry selection, checksum verification, and model loading implemented and tested |
| FR-13 | Request estimate | The system shall allow an Advisor to request an outcome estimate for an individual student using the published model. | `uml/use_case.puml` (Request outcome estimate); `uml/sequences/07_request_outcome_estimate.drawio`; `docs/use_cases.md`; `docs/ml_documentation.md` §9; `docs/requirements.md` §4 | v0.2.0-design → v0.2.0 | `src/api` (prediction endpoint), `src/dashboard`, prediction service | `tests/test_api.py::test_prediction_api_runs_published_model_and_persists_real_result`; `tests/test_api.py::test_administrator_cannot_request_a_prediction` | Administrator denial passed. Real-model Advisor prediction returned HTTP 503 in GitHub Actions run #1. Corrective action pending (DEF-02). |
| FR-14 | Display estimate | The system shall present the estimate as one of Dropout, Enrolled, or Graduate. | `uml/sequences/07_request_outcome_estimate.drawio`; `uml/class_diagram.drawio` (OutcomeClass); `uml/erd.drawio` (PREDICTION.predicted_outcome); `docs/ml_documentation.md` §9 | v0.2.0-design → v0.2.0 | `src/api`, `src/dashboard` | `tests/test_api.py::test_prediction_api_runs_published_model_and_persists_real_result` | API outcome is tested; dashboard result display is implemented, manual UI review remains |
| FR-15 | Display probabilities | The system shall display the probability of each outcome class alongside the estimate. | `uml/sequences/07_request_outcome_estimate.drawio`; `uml/erd.drawio` (three class probability fields); `docs/ml_documentation.md` §9 | v0.2.0-design → v0.2.0 | `src/api`, `src/db`, `src/dashboard` | `tests/test_api.py::test_prediction_api_runs_published_model_and_persists_real_result`; `tests/test_predictor.py::test_registered_project_artifact_returns_real_model_probabilities` | Model/API probability values and their sum are tested; dashboard chart is implemented, manual UI review remains |
| FR-16 | Display model version | The system shall display the model version and the time of generation with every estimate. | `uml/sequences/07_request_outcome_estimate.drawio`; `uml/erd.drawio` (PREDICTION.model_version_id, generated_at); `docs/architecture.md` §4.4 | v0.2.0-design → v0.2.0 | `src/api`, `src/db`, `src/dashboard` | `tests/test_api.py::test_prediction_api_runs_published_model_and_persists_real_result` | Version and timestamp are returned and persisted; dashboard captions are implemented |
| FR-17 | Decision-support disclaimer | The system shall label every displayed estimate as decision-support information and state that it is not an automatic decision about the student. | `uml/sequences/07_request_outcome_estimate.drawio`; `docs/architecture.md` §4.1, §8; `docs/use_cases.md`; `docs/ml_documentation.md` §§1, 4 | v0.2.0-design → v0.2.0 | `src/api`, `src/dashboard` | `tests/test_api.py::test_prediction_api_saves_model_response_and_returns_it_in_history` | API disclaimer verified using a simulated model. Dashboard verification pending. |
| FR-18 | Prediction history | The system shall store each generated estimate and display the previous estimates for a student. | `uml/use_case.puml`; `uml/erd.drawio` (PREDICTION); `docs/use_cases.md`; `docs/ml_documentation.md` §9 | v0.2.0-design → v0.2.0 | `src/db`, `src/api`, `src/dashboard` | `tests/test_api.py::test_prediction_api_runs_published_model_and_persists_real_result`; `tests/test_dashboard_frontend.py::test_all_protected_api_calls_send_bearer_token` | API persists and returns history; dashboard now loads saved history for the selected student |
| FR-19 | Override or dismiss estimate | The system shall allow an Advisor to override or dismiss an estimate by giving a reason, and shall keep the original estimate on record. | `uml/use_case.puml` (Override or dismiss estimate); `uml/class_diagram.drawio` (Prediction.recordOverride, recordDismissal; DecisionStatus enum); `uml/erd.drawio` (PREDICTION.override_outcome, decision_status, decision_reason); `docs/use_cases.md` (Override or Dismiss an Estimate); state and activity updates (planned) | v0.1.0-design (data model); v0.4.0-design → v0.4.0 | `src/api`, `src/db`, `src/dashboard` | Workflow and database tests (reason required; original estimate retained; Administrator denied) | Planned |
 
### 5.3 Explanations
 
| Requirement ID | Requirement | Description | Use Case / Design Element | Increment / Version | Implementation Module(s) | Test(s) | Status |
|---|---|---|---|---|---|---|---|
| FR-20 | Individual explanation | The system shall show the main factors contributing to an individual estimate, using the explanation method documented in the architecture. | `uml/sequences/07_request_outcome_estimate.drawio`; `uml/sequences/17_generate_prediction_explanation.drawio`; `docs/explainability_method_comparison.md`; `src/README.md` (explanation API) | v0.3.0-design → v0.3.0 | `src/ml/explain.py`, `src/ml/predictor.py`, `src/api`, `src/db` | `tests/test_explainability.py`; `tests/test_api.py` | Implemented with same-version prediction linkage and saved retrieval. Synthetic tests previously passed. GitHub Actions run #1 identified a SHAP probability reconstruction failure during real-model integration testing (DEF-01). |
| FR-21 | Global feature summary | The system shall provide a summary of the features that are most important to the model overall. | `uml/explainability_component.drawio`; `uml/sequences/17_generate_prediction_explanation.drawio`; `docs/ml_documentation.md` §9.2; `src/README.md` (feature importance API) | v0.3.0-design → v0.3.0 | `src/ml/global_importance.py`, `src/api` | `tests/test_explainability.py::test_global_importance_is_multiclass_ranked_and_reproducible`; global importance API test in `tests/test_api.py` | Implemented with multiclass equal-class aggregation and version/checksum-bound exports/route. Synthetic calculation and API fixture pass; production artifact output is unavailable locally. |
 
### 5.4 Follow-up Workflow
 
| Requirement ID | Requirement | Description | Use Case / Design Element | Increment / Version | Implementation Module(s) | Test(s) | Status |
|---|---|---|---|---|---|---|---|
| FR-22 | Record follow-up action | The system shall allow an Advisor to record a follow-up action for a student with action type, note, assignee, date, and initial status Open, optionally linked to a prediction. | `uml/activity_diagram.puml` (create follow-up as Open, optional prediction link); `uml/use_case.puml` (Create and update follow-up); `uml/class_diagram.drawio` (FollowUpAction); `uml/erd.drawio` (FOLLOW_UP_ACTION); `docs/use_cases.md` (Manage Advisor Follow-Up, steps 1-3) | v0.1.0-design (data model); v0.4.0-design → v0.4.0 | `src/api`, `src/db`, `src/dashboard` | Workflow and database tests (fields, initial status Open, optional link) | Planned |
| FR-23 | Update follow-up | The system shall allow an Advisor to add notes and change the status of a follow-up through Open, In progress, Resolved, and Closed, and shall reject invalid transitions. | `uml/activity_diagram.puml` (add note, request status change, invalid transition rejected); `uml/class_diagram.drawio` (FollowUpAction.addNote, changeStatus; FollowUpStatus enum); `uml/erd.drawio` (FOLLOW_UP_STATUS_HISTORY); `docs/use_cases.md` (steps 4-5); state diagram (planned) | v0.1.0-design (data model); v0.4.0-design → v0.4.0 | `src/api`, `src/db` | Workflow tests (every valid and invalid transition); database tests (notes appended, not overwritten) | Planned |
| FR-24 | View follow-up history | The system shall allow authorized users to view a student's follow-up actions and their current status and history. | `uml/use_case.puml` (View follow-up history); `uml/erd.drawio` (FOLLOW_UP_STATUS_HISTORY); `docs/use_cases.md` (step 6: both roles can view) | v0.1.0-design (data model); v0.4.0-design → v0.4.0 | `src/api`, `src/db`, `src/dashboard` | Workflow and database tests (status and history shown); access test (Administrator read-only) | Planned |
 
### 5.5 Administration, Reporting, and Responsible AI
 
| Requirement ID | Requirement | Description | Use Case / Design Element | Increment / Version | Implementation Module(s) | Test(s) | Status |
|---|---|---|---|---|---|---|---|
| FR-25 | Audit recording | The system shall record an audit entry (action, actor, time) for prediction requests, estimate overrides, follow-up changes, report exports, and user-management changes. | `uml/class_diagram.drawio` (AuditEvent); `uml/erd.drawio` (AUDIT_EVENT); `uml/sequences/07_request_outcome_estimate.drawio`; `uml/sequences/08_override_dismiss_estimate.drawio`; `uml/sequences/09_create_update_follow_up.drawio`; `uml/sequences/11_export_report_csv.drawio`; `uml/sequences/12_manage_user_accounts_roles.drawio`; `uml/activity_diagram.puml`; `docs/use_cases.md`; DFD (planned) | v0.1.0-design (data model); v0.2.0 (prediction requests); v0.4.0 (overrides, follow-up changes); v0.5.0 (report exports, user management) | `src/api`, `src/db` (audit table and writer) | Integration tests; database tests (one test per audited action type) | Planned |
| FR-26 | View audit log | The system shall allow an Administrator to view the audit log. | `uml/use_case.puml` (View audit log); `docs/use_cases.md` (Manage Accounts and Review the Audit Log, step 3); audit view mock-up (planned) | v0.5.0-design → v0.5.0 | `src/api`, `src/dashboard` | Access-control tests (Administrator only) | Planned |
| FR-27 | Cohort reports | The system shall allow an Administrator to view cohort-level summaries of predicted outcomes, filterable by course and risk level. | `uml/use_case.puml` (Review cohort reports); `docs/use_cases.md` (Review and Export Cohort Reports, steps 1-2); report mock-up and DFD (planned); risk-level definition (planned) | v0.5.0-design → v0.5.0 | `src/api`, `src/dashboard` | Tests (filter by course and risk level); demo; access test (Advisor denied) | Planned |
| FR-28 | Export reports | The system shall allow an Administrator to export permitted report data as CSV. | `uml/use_case.puml` (Export report data as CSV); `docs/use_cases.md` (step 3); export mock-up and DFD (planned); definition of permitted report data (planned) | v0.5.0-design → v0.5.0 | `src/api` | Tests (export content; synthetic identities only; export audited) | Planned |
| FR-29 | Manage user accounts | The system shall allow an Administrator to create, deactivate, and assign roles to user accounts. | `uml/use_case.puml` (Manage user accounts and roles); `uml/erd.drawio` (USER.is_active, role); `docs/use_cases.md` (Manage Accounts, steps 1-2); user management mock-up (planned) | v0.5.0-design → v0.5.0 | `src/api`, `src/dashboard`, `src/db` | Tests (create, deactivate, assign role; changes audited); access-control tests | Planned |
| FR-30 | Model limitations page | The system shall provide a page describing intended use, model performance, known limitations, and the decision-support disclaimer. | `uml/use_case.puml` (View model information); `uml/class_diagram.drawio` and `uml/erd.drawio` (ModelVersion intended_use, limitations); `docs/use_cases.md` (Review Model Information, step 1); limitations page mock-up (planned) | v0.5.0-design → v0.5.0 | `src/dashboard` | Demo; tests (page shows intended use, performance, limitations, disclaimer) | Planned |
 
## 6. Non-Functional Requirements
 
| Requirement ID | Category | Requirement | Design Element / Evidence | Increment / Version | Implementation Module(s) | Test(s) | Status |
|---|---|---|---|---|---|---|---|
| NFR-01 | Usability | The dashboard shall use consistent labels and navigation for records, predictions, explanations, follow-ups, reports, and model limitations, so an Advisor can reach any of them within three clicks of the home page. | Navigation structure in `docs/architecture.md` §4.1; final usability check | v1.0.0 | `src/dashboard` | Usability check (every feature within three clicks of home) | Planned |
| NFR-02 | Performance | Under the documented demonstration setup, student search, record view, and dashboard pages shall load within 3 seconds. | `docs/architecture.md` §4.1 (demo setup) | v0.1.0 (search, record view, dashboard); re-checked at v1.0.0 | `src/api`, `src/dashboard` | Demo timing (under 3 seconds) | Planned |
| NFR-03 | Prediction response time | Under the documented demonstration setup, a valid prediction request shall complete within 5 seconds, excluding initial startup and model loading. | `uml/sequences/07_request_outcome_estimate.drawio`; `docs/ml_documentation.md` §9 | v0.2.0 | `src/api`, prediction service | Demo timing; system test (under 5 seconds, excluding startup and model loading) | Design documented; measurement pending |
| NFR-04 | Reliability | If a prediction cannot be generated because of invalid input or an unavailable model, the system shall show an understandable error and shall not present a fabricated or stale estimate as a new result. The system shall not crash on invalid input. | `uml/sequences/07_request_outcome_estimate.drawio`; `uml/c4_container.drawio`; `docs/architecture.md` §4.4, §8; `docs/ml_documentation.md` §9 | v0.2.0-design → v0.2.0 | `src/api`, `src/dashboard` | `tests/test_api.py::test_prediction_api_maps_model_errors_and_saves_no_history`; `tests/test_predictor.py::test_no_registered_model_raises_clear_error` | API returns 422/503 without saving a new estimate; dashboard shows an API error |
| NFR-05 | Data integrity | Data stored by the system (predictions, follow-ups, users, audit entries) shall persist across application restarts. | `uml/c4_container.drawio` (Application Database); `docs/architecture.md` §4.3 | v0.1.0 (users, students); v0.2.0 (predictions, audit); v0.4.0 (follow-ups); verified at v1.0.0 | `src/db` | Database tests (data survives application restart) | Planned |
| NFR-06 | Privacy | The dashboard, exports, and repository shall contain only synthetic identities and shall not require real student personal data. | `uml/c4_container.drawio` (Data Loading Script); `docs/architecture.md` §7, §8 | v0.1.0 (loader); v0.5.0 (CSV export); verified at v1.0.0 | `src/scripts`, `src/api`, `src/dashboard` | Loader test; export tests; repository check (no raw dataset or real data) | Planned |
| NFR-07 | Security | Protected functions shall be available only to signed-in users, role-based authorization shall be enforced on the server side, and passwords shall be stored hashed. | `uml/class_diagram.drawio` (User.passwordHash); `uml/erd.drawio` (USER.password_hash); `uml/sequences/01_sign_in_sign_out.drawio`; `uml/sequences/07_request_outcome_estimate.drawio` (server-side role check); `docs/architecture.md` §4.2 | v0.1.0-design → v0.1.0 | `src/api`, `src/db` | `tests/test_api.py::test_student_list_requires_sign_in`; `tests/test_api.py::test_advisor_and_administrator_role_permissions`; `tests/test_security.py::test_password_hash_verifies_only_the_original_password` | Implemented; tests pass |
| NFR-08 | Auditability | Audit entries shall be timestamped and attributable to a user, and shall not be modifiable or deletable through the application. | `uml/erd.drawio` (AUDIT_EVENT.occurred_at, actor_user_id); `uml/class_diagram.drawio` (AuditEvent); audit view mock-up (planned) | v0.2.0 (foundation); v0.5.0 | `src/api`, `src/db` | Access-control tests (no edit or delete path); integration tests (timestamp and actor present) | Planned |
| NFR-09 | Explainability | Explanations shall use language understandable to an Advisor and shall not imply that contributing factors establish causation. | `docs/explainability_method_comparison.md`; `docs/explainability_design.md`; `docs/architecture.md` | v0.3.0-design → v0.3.0 | `src/ml/explain.py`, API response | `tests/test_explainability.py::test_individual_contributions_are_ranked_and_directions_match_sign` | Implemented model-association wording and non-causal disclaimer; synthetic wording test passes. Dashboard presentation remains outside this API/ML increment. |
| NFR-10 | Responsible use | The system shall not automate student decisions, interventions, or notifications. Sensitive attributes (gender, nationality, marital status, age at enrollment) shall be identified in the ML documentation together with how the team handles them. | `docs/architecture.md` §1; `docs/ml_documentation.md` §§1, 4, 10; prediction sequence contains no automatic action | v0.2.0-design; v0.2.0-model; v0.5.0-design | `src/ml`, `src/api` | Documentation review; component tests; check that no notification or automation feature exists | Design documented; implementation review pending |
| NFR-11 | Maintainability | Data access, model training and evaluation, prediction logic, and the user interface shall be organized as separable modules documented in `docs/architecture.md`. | `docs/architecture.md` §3, §4; `uml/c4_container.drawio` | v0.1.0-design; verified at v1.0.0 | `src/db`, `src/ml`, `src/api`, `src/dashboard`, `src/scripts` | Architecture review (modules match `docs/architecture.md`) | Design done; implementation planned |
| NFR-12 | Reproducibility | Dataset source, preprocessing, evaluation process, and random seed shall be documented, and the model version used for every estimate shall be recorded, so that results can be repeated. | `docs/ml_documentation.md` §§2, 5–8; `docs/model_evaluation.md`; `uml/erd.drawio` (MODEL_VERSION provenance and PREDICTION.model_version_id) | v0.2.0-design → v0.2.0-model; v0.2.0 (version recorded per estimate) | `src/ml`, `models/`, `src/db` | Recorded run metadata and dataset fingerprint; rerun comparison and prediction integration remain to be checked | Training inputs, seed, splits, metrics, artifact metadata and registered version recorded |
| NFR-13 | Compatibility | The dashboard shall work on current desktop versions of Chrome, Edge, and Firefox. | Final checks | v1.0.0 | `src/dashboard` | Browser compatibility check (current Chrome, Edge, Firefox) | Planned |
| NFR-14 | Accessibility | The primary workflows shall use readable text, meaningful labels, and keyboard-operable controls. | Final checks | v1.0.0 | `src/dashboard` | Accessibility check (readable text, labels, keyboard operation) | Planned |
| NFR-15 | Scalability | The design shall allow more student records and users to be added without major architectural change. | `docs/architecture.md` §3 (SQLite with PostgreSQL option), §4.3 | v1.0.0 | `src/db`, `src/api` | Design review note | Planned |
| NFR-16 | Testability | Every working increment shall include automated tests that pass before the pull request is merged. | Test plan and commands in `docs/testing.md` | Every working increment (v0.1.0 onward) | `tests/` | Full suite: `.venv\\Scripts\\python.exe -m pytest -q` (60 passed on 2026-12-22) | Tests pass for current repository snapshot; retain this check for future increments |
| NFR-17 | Portability | The system shall run from documented, reproducible instructions on a clean machine. | Run instructions in README (planned) | v1.0.0 | `README.md` | Clean-machine install | Planned |
 
## Release roll-up
 
Taken from the Plan table in `docs/incremental_development_plan.md`.
 
| Release | Requirements covered |
|---|---|
| v0.1.0-design | FR-01..FR-10, FR-25 |
| v0.1.0 | FR-01..FR-10; NFR-02, NFR-07 |
| v0.2.0-design | FR-11..FR-18; NFR-10, NFR-12 |
| v0.2.0-model | FR-11, FR-12; NFR-10, NFR-12 |
| v0.2.0 | FR-13..FR-18, FR-25 (start); NFR-03, NFR-04 |
| v0.3.0-design | FR-20, FR-21; NFR-09 |
| v0.3.0 | FR-20, FR-21; NFR-09 |
| v0.4.0-design | FR-19, FR-22..FR-24 |
| v0.4.0 | FR-19, FR-22..FR-25 |
| v0.5.0-design | FR-25..FR-30 |
| v0.5.0 | FR-25..FR-30; NFR-06, NFR-08 (acceptance criteria) |
| v1.0.0 | All FR and NFR; NFR-01, NFR-13, NFR-14, NFR-17 |
## v0.2.0 Integration Testing and Verification

**Responsible member:** Randa Altajee – Member 4

**Testing framework:** Pytest and GitHub Actions

### Requirements Verification

| Requirement ID | Requirement | Test Reference | Verification Status |
|---|---|---|---|
| FR-01 | User authentication | TC-09 | Passed |
| FR-13 | Request student outcome estimate | TC-03, TC-08 | Partially verified |
| FR-14 | Display predicted outcome | TC-04 | UI verification pending |
| FR-15 | Display prediction probabilities | TC-05, TC-06 | Partially verified |
| FR-16 | Display model version and timestamp | TC-14, TC-15 | Partially verified |
| FR-17 | Decision-support disclaimer | test_prediction_api_saves_model_response_and_returns_it_in_history | API notice verified with simulated model. UI verification pending. |
| FR-18 | Prediction history and persistence | TC-12, TC-13, TC-16, TC-17 | API tests passed with simulated model |
| FR-20 | Individual prediction explanation | Real-model integration tests | Failed – DEF-01 |
| NFR-16 | Automated testing | GitHub Actions workflow | Implemented – failures pending resolution |

### Additional Test Coverage

| Test ID | Test Function | Status |
|---|---|---|
| TC-08 | test_prediction_for_nonexistent_student | Passed |
| TC-09 | test_prediction_without_authentication | Passed |
| TC-16 | test_failed_prediction_preserves_existing_history | Passed |
| TC-17 | test_repeated_predictions_preserve_history | Passed |

### Defect Traceability

| Defect ID | Related Requirement | Description | Status |
|---|---|---|---|
| DEF-01 | FR-20 | SHAP probability reconstruction failure | Open |
| DEF-02 | FR-13 | Real-model prediction returns HTTP 503 | Open |

### Verification Evidence

- [Prediction Test Plan](v0.2.0_prediction_test_plan.md)
- [Integration Test Report](v0.2.0_integration_test_report.md)
- [API Tests](../tests/test_api.py)
- [Predictor Tests](../tests/test_predictor.py)
- [Preprocessing Tests](../tests/test_preprocessing.py)
- [Updated Sequence Diagram](../uml/sequences/07_request_outcome_estimate.drawio)
- [GitHub Actions Test Run](https://github.com/zeinalmajaly/SE-GP02/actions/runs/51650236758)

### Overall Verification Status

32 automated tests were executed, with 30 passing and 2 failing.
The recorded pass rate was 93.75%.

Full integration acceptance remains pending until the identified
defects are resolved and regression testing passes.
