# Sequence Diagram Index

Each sequence diagram is a separate editable draw.io file in [`uml/sequences/`](../uml/sequences/). The first 15 correspond one-to-one with the use-case bubbles in [`uml/use_case.puml`](../uml/use_case.puml). File 16 is the separate follow-up workflow in [`uml/activity_diagram.puml`](../uml/activity_diagram.puml); file 17 documents the v0.3.0 prediction/explanation workflow.

| Use case / activity | Editable draw.io file | PNG preview | Requirement links |
|---|---|---|---|
| Sign in and sign out | [`01_sign_in_sign_out.drawio`](../uml/sequences/01_sign_in_sign_out.drawio) | [Preview](../uml/rendered/01_sign_in_sign_out.png) | FR-01, FR-03 |
| View dashboard analytics | [`02_view_dashboard_analytics.drawio`](../uml/sequences/02_view_dashboard_analytics.drawio) | [Preview](../uml/rendered/02_view_dashboard_analytics.png) | FR-09 |
| Search and view student records | [`03_search_view_student_records.drawio`](../uml/sequences/03_search_view_student_records.drawio) | [Preview](../uml/rendered/03_search_view_student_records.png) | FR-05 to FR-08, FR-10 |
| View prediction history and explanations | [`04_view_prediction_history_explanations.drawio`](../uml/sequences/04_view_prediction_history_explanations.drawio) | [Preview](../uml/rendered/04_view_prediction_history_explanations.png) | FR-18, FR-20 |
| View follow-up history | [`05_view_follow_up_history.drawio`](../uml/sequences/05_view_follow_up_history.drawio) | [Preview](../uml/rendered/05_view_follow_up_history.png) | FR-24 |
| View model information | [`06_view_model_information.drawio`](../uml/sequences/06_view_model_information.drawio) | [Preview](../uml/rendered/06_view_model_information.png) | FR-21, FR-30 |
| Request an outcome estimate | [`07_request_outcome_estimate.drawio`](../uml/sequences/07_request_outcome_estimate.drawio) | [Preview](../uml/rendered/07_request_outcome_estimate.png) | FR-13 to FR-18, FR-25 |
| Accept, override, or dismiss a prediction | [`08_override_dismiss_estimate.drawio`](../uml/sequences/08_override_dismiss_estimate.drawio) | [Preview](../uml/rendered/08_override_dismiss_estimate.png) | FR-19, FR-25 |
| Create and update follow-up | [`09_create_update_follow_up.drawio`](../uml/sequences/09_create_update_follow_up.drawio) | [Preview](../uml/rendered/09_create_update_follow_up.png) | FR-22 to FR-25 |
| Review cohort reports | [`10_review_cohort_reports.drawio`](../uml/sequences/10_review_cohort_reports.drawio) | [Preview](../uml/rendered/10_review_cohort_reports.png) | FR-27 |
| Export report data as CSV | [`11_export_report_csv.drawio`](../uml/sequences/11_export_report_csv.drawio) | [Preview](../uml/rendered/11_export_report_csv.png) | FR-25, FR-28 |
| Manage user accounts and roles | [`12_manage_user_accounts_roles.drawio`](../uml/sequences/12_manage_user_accounts_roles.drawio) | [Preview](../uml/rendered/12_manage_user_accounts_roles.png) | FR-25, FR-29 |
| View audit log | [`13_view_audit_log.drawio`](../uml/sequences/13_view_audit_log.drawio) | [Preview](../uml/rendered/13_view_audit_log.png) | FR-26 |
| Load dataset and create synthetic identities | [`14_load_dataset_synthetic_identities.drawio`](../uml/sequences/14_load_dataset_synthetic_identities.drawio) | [Preview](../uml/rendered/14_load_dataset_synthetic_identities.png) | FR-04 |
| Train, evaluate, and publish model | [`15_train_evaluate_publish_model.drawio`](../uml/sequences/15_train_evaluate_publish_model.drawio) | [Preview](../uml/rendered/15_train_evaluate_publish_model.png) | FR-11, FR-12 |
| Follow-up activity workflow | [`16_follow_up_activity_workflow.drawio`](../uml/sequences/16_follow_up_activity_workflow.drawio) | [Preview](../uml/rendered/16_follow_up_activity_workflow.png) | FR-22 to FR-25 |
| Generate prediction and explanation (v0.3.0) | [`17_generate_prediction_explanation.drawio`](../uml/sequences/17_generate_prediction_explanation.drawio) | Editable source; no PNG export | FR-13, FR-20, FR-25 |

The earlier [`uml/sequence_diagram.puml`](../uml/sequence_diagram.puml) is a PlantUML version of the estimate-request scenario. The separate draw.io files above are the requested deliverables.
