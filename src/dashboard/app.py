"""Streamlit login, dashboard, student list, and profile views."""
from __future__ import annotations

from datetime import date

import pandas as pd
import streamlit as st

from src.dashboard.api_client import APIClient, APIError, DEFAULT_API_BASE_URL
from src.dashboard.components import (
    apply_theme,
    decision_support_notice,
    global_feature_importance_chart,
    kpi_cards,
    outcome_bar_chart,
    outcome_chart,
    page_heading,
    prediction_explanation,
    prediction_review_summary,
    prediction_result,
)

st.set_page_config(page_title="AI Student Success Support System", page_icon="🎓", layout="wide")
apply_theme()

if "api_base_url" not in st.session_state:
    st.session_state.api_base_url = DEFAULT_API_BASE_URL
if "access_token" not in st.session_state:
    st.session_state.access_token = None
if "user" not in st.session_state:
    st.session_state.user = None
if "prediction_student_id" not in st.session_state:
    st.session_state.prediction_student_id = None
if "selected_student_id" not in st.session_state:
    st.session_state.selected_student_id = None
if "students_current_page" not in st.session_state:
    st.session_state.students_current_page = 1
if "applied_student_filters" not in st.session_state:
    st.session_state.applied_student_filters = {"search": "", "course": None, "outcome": None}


def sign_out() -> None:
    """End the API session and clear authenticated frontend state."""
    try:
        APIClient(st.session_state.api_base_url, st.session_state.access_token).logout()
    except APIError as exc:
        st.warning(f"The API could not confirm logout: {exc}")
    st.session_state.access_token = None
    st.session_state.user = None
    st.session_state.selected_student_id = None
    st.session_state.current_page = "Dashboard"
    st.session_state.pop("available_courses", None)
    st.session_state.pop("prediction_history_cache", None)
    st.session_state.pop("prediction_history_cache_user_id", None)
    st.session_state.pop("prediction_history_next_order", None)
    st.session_state.pop("latest_prediction", None)
    st.rerun()


def return_to_login() -> None:
    st.session_state.access_token = None
    st.session_state.user = None
    st.session_state.selected_student_id = None
    st.session_state.current_page = "Dashboard"
    st.session_state.pop("available_courses", None)
    st.session_state.pop("prediction_history_cache", None)
    st.session_state.pop("prediction_history_cache_user_id", None)
    st.session_state.pop("prediction_history_next_order", None)
    st.session_state.pop("latest_prediction", None)
    st.rerun()


def show_api_error(exc: APIError, action: str) -> None:
    if exc.status_code == 401:
        st.error("Your session has expired. Please sign in again.")
        return_to_login()
    elif exc.status_code == 403:
        st.error(f"This account is not authorized to {action}. Contact an administrator if you need access.")
    elif exc.status_code == 404:
        st.error("That student record could not be found. It may have been removed.")
    else:
        st.error(f"We could not {action}. {exc}")


def navigate_to_profile(student_id: str) -> None:
    st.session_state.selected_student_id = student_id
    st.session_state.current_page = "Student Profile"


def navigate_to_students() -> None:
    st.session_state.selected_student_id = None
    st.session_state.current_page = "Student List"


def remember_prediction_history(records: list[dict], user_id: int) -> None:
    """Append successful button-generated predictions in session insertion order."""
    if st.session_state.get("prediction_history_cache_user_id") != user_id:
        st.session_state.prediction_history_cache_user_id = user_id
        st.session_state.prediction_history_cache = {}
        st.session_state.prediction_history_next_order = 0

    cached = st.session_state.get("prediction_history_cache", {})
    next_order = st.session_state.get("prediction_history_next_order", 0)
    for prediction in records:
        if not isinstance(prediction, dict):
            continue
        student_id = prediction.get("student_id")
        prediction_id = prediction.get("prediction_id")
        if not isinstance(student_id, str) or not isinstance(prediction_id, str):
            continue
        student_records = cached.setdefault(student_id, [])
        existing = next((item for item in student_records if item.get("prediction_id") == prediction_id), None)
        if existing is None:
            next_order += 1
        cached_prediction = dict(prediction)
        cached_prediction["_session_order"] = existing.get("_session_order", next_order) if existing else next_order
        student_records[:] = [item for item in student_records if item.get("prediction_id") != prediction_id]
        student_records.append(cached_prediction)

    st.session_state.prediction_history_cache = cached
    st.session_state.prediction_history_next_order = next_order


def render_prediction_review(client: APIClient, history: list[dict[str, object]]) -> None:
    """Render original prediction data and the selected Advisor review separately."""
    valid_history = [
        item for item in history
        if isinstance(item, dict)
        and isinstance(item.get("prediction_id"), str)
        and isinstance(item.get("predicted_outcome"), str)
    ]
    if not valid_history:
        st.info("Generate a prediction before recording an Advisor review.")
        return

    selected_id = st.selectbox(
        "Prediction to review",
        [item["prediction_id"] for item in valid_history],
        format_func=lambda value: next(
            f"{value} — original model prediction: "
            f"{next_item.get('predicted_outcome', 'Unavailable')}"
            for next_item in valid_history
            if next_item.get("prediction_id") == value
        ),
        key="prediction_review_selector",
    )
    selected = next(item for item in valid_history if item["prediction_id"] == selected_id)
    prediction_result(selected)
    prediction_review_summary(selected)

    if st.session_state.user.get("role") != "Advisor" or isinstance(selected.get("review"), dict):
        return

    action = st.radio(
        "Advisor decision",
        ["Accept", "Override", "Dismiss"],
        horizontal=True,
        key=f"review_action_{selected_id}",
    )
    outcome = None
    reason = None
    if action == "Override":
        outcome = st.selectbox(
            "Human-reviewed outcome",
            ["Dropout", "Enrolled", "Graduate"],
            key=f"review_outcome_{selected_id}",
        )
        reason = st.text_area("Reason for override", key=f"review_reason_{selected_id}")
    elif action == "Dismiss":
        reason = st.text_area("Reason for dismissal", key=f"review_reason_{selected_id}")

    if st.button("Save Advisor Review", key=f"save_review_{selected_id}"):
        try:
            if action == "Accept":
                client.accept_prediction(selected_id)
            elif action == "Override":
                client.override_prediction(selected_id, outcome or "", reason or "")
            else:
                client.dismiss_prediction(selected_id, reason or "")
            st.success("Advisor review saved. The original model prediction was preserved.")
            st.rerun()
        except APIError as exc:
            show_api_error(exc, "save this Advisor review")


def render_follow_up_workflow(
    client: APIClient,
    student_id: str,
    history: list[dict[str, object]],
) -> None:
    """Display follow-up history and expose the Advisor create action."""
    st.markdown("### Advisor Follow-Ups")
    try:
        follow_ups = client.student_follow_up_history(student_id)
    except APIError as exc:
        show_api_error(exc, "load this student's follow-up history")
        follow_ups = []

    if follow_ups:
        for action in follow_ups:
            with st.expander(f"{action.get('action_type', 'Follow-up')} — {action.get('status', 'Unknown')}"):
                st.caption(f"Due: {action.get('due_date', 'Not available')}")
                if action.get("prediction_id"):
                    st.caption(f"Linked prediction: {action['prediction_id']}")
                for entry in action.get("history", []):
                    note = entry.get("note")
                    if isinstance(note, str) and note.strip():
                        st.write(f"{entry.get('changed_at', '')}: {note}")
                if st.session_state.user.get("role") == "Advisor" and action.get("status") != "Closed":
                    next_status = {
                        "Open": "In progress",
                        "In progress": "Resolved",
                        "Resolved": "Closed",
                    }.get(action.get("status"))
                    with st.form(f"update_follow_up_{action.get('action_id')}"):
                        note_update = st.text_area("Add a follow-up note")
                        status_options = ["No status change"]
                        if next_status:
                            status_options.append(next_status)
                        status_choice = st.selectbox(
                            "Status update",
                            status_options,
                            key=f"follow_up_status_{action.get('action_id')}",
                        )
                        submitted = st.form_submit_button("Save follow-up update")
                    if submitted:
                        try:
                            client.update_follow_up(
                                action["action_id"],
                                note=note_update or None,
                                status=None if status_choice == "No status change" else status_choice,
                            )
                            st.success("Follow-up updated.")
                            st.rerun()
                        except APIError as exc:
                            show_api_error(exc, "update this follow-up")
    else:
        st.info("No follow-up actions are recorded for this student.")

    if st.session_state.user.get("role") != "Advisor":
        return
    predictions = [
        item for item in history
        if isinstance(item.get("prediction_id"), str)
    ]
    with st.expander("Record a follow-up action"):
        with st.form(f"create_follow_up_{student_id}"):
            action_type = st.text_input("Action type")
            note = st.text_area("Initial note")
            due_date = st.date_input("Due date", value=date.today())
            prediction_options = [None, *[item["prediction_id"] for item in predictions]]
            prediction_id = st.selectbox(
                "Linked prediction (optional)",
                prediction_options,
                format_func=lambda value: "No linked prediction" if value is None else value,
            )
            submitted = st.form_submit_button("Create follow-up")
        if submitted:
            try:
                client.create_follow_up(
                    student_id,
                    assignee_user_id=int(st.session_state.user["id"]),
                    action_type=action_type,
                    note=note,
                    due_date=due_date.isoformat(),
                    prediction_id=prediction_id,
                )
                st.success("Follow-up created.")
                st.rerun()
            except APIError as exc:
                show_api_error(exc, "create this follow-up")

def change_student_page(delta: int) -> None:
    st.session_state.students_current_page = max(1, st.session_state.students_current_page + delta)


def display_feature_section(title: str, fields: list[tuple[str, str]], features: dict) -> None:
    """Render requested profile fields in a card, using exact dataset keys."""
    with st.container(border=True):
        st.subheader(title)
        columns = st.columns(2)
        for index, (label, feature_key) in enumerate(fields):
            value = features.get(feature_key)
            missing = value is None or (isinstance(value, str) and not value.strip())
            if not missing and isinstance(value, float):
                missing = pd.isna(value)
            if missing:
                shown_value = "Not available"
            elif isinstance(value, float) and value.is_integer():
                shown_value = f"{value:.0f}"
            else:
                shown_value = str(value)
            columns[index % 2].metric(label, shown_value)

if not st.session_state.user or not st.session_state.access_token:
    with st.sidebar:
        st.markdown("## 🎓 Student Success")
        st.caption("Authorized Advisor and Administrator access")
        st.text_input("API base URL", key="api_base_url", help="Defaults to http://127.0.0.1:8000")
    _, card, _ = st.columns([1, 1.05, 1])
    with card:
        st.markdown('<div class="login-brand">AI Student Success Support System</div>', unsafe_allow_html=True)
        st.markdown('<div class="login-caption">Sign in to continue to your dashboard</div>', unsafe_allow_html=True)
        with st.container(border=True):
            st.subheader("Welcome back")
            with st.form("login_form", clear_on_submit=False):
                email = st.text_input("Email address", placeholder="user@example.com", autocomplete="email")
                password = st.text_input("Password", type="password", autocomplete="current-password")
                submitted = st.form_submit_button("Login", type="primary", use_container_width=True)
            if submitted:
                normalized_email = email.strip()
                if not normalized_email or not password:
                    st.error("Enter both your email address and password.")
                else:
                    try:
                        with st.spinner("Signing in…"):
                            result = APIClient(st.session_state.api_base_url).login(normalized_email, password)
                        access_token = result.get("access_token")
                        user = result.get("user")
                        if not access_token or not isinstance(user, dict):
                            st.error("The API returned an incomplete sign-in response. Please try again.")
                        else:
                            st.session_state.access_token = access_token
                            st.session_state.user = user
                            st.session_state.current_page = "Dashboard"
                            st.rerun()
                    except APIError as exc:
                        if exc.status_code == 401:
                            st.error("The email or password is incorrect. Check your details and try again.")
                        elif exc.status_code is not None:
                            st.error(f"Sign-in failed: {exc}")
                        else:
                            st.error(f"Unable to connect to the sign-in service. {exc}")
        st.caption("Authorized Advisors and Administrators only")
    st.stop()

with st.sidebar:
    st.markdown("## 🎓 Student Success")
    st.caption("AI Student Success Support System")

    st.markdown(f"**{st.session_state.user.get('full_name', 'User')}**")
    st.caption(st.session_state.user.get("role", "Staff"))
    st.divider()

    if st.button("Dashboard", key="nav_dashboard", use_container_width=True):
        st.session_state.current_page = "Dashboard"

    if st.button("Student List", key="nav_students", use_container_width=True):
        st.session_state.current_page = "Student List"

    if st.button("Student Prediction", key="nav_prediction", use_container_width=True):
        st.session_state.current_page = "Student Prediction"

    if st.session_state.selected_student_id:
        if st.button("Student Profile", key="nav_profile", use_container_width=True):
            st.session_state.current_page = "Student Profile"

    page = st.session_state.get("current_page", "Dashboard")

    if st.button("Logout", use_container_width=True):
        sign_out()

client = APIClient(st.session_state.api_base_url, st.session_state.access_token)

if page == "Dashboard":
    page_heading(
        "Dashboard",
        f"Welcome, {st.session_state.user.get('full_name', 'User')}. Here is the latest cohort overview.",
    )
    decision_support_notice()
    try:
        with st.spinner("Loading cohort outcomes…"):
            summary = client.outcome_summary()
        counts = summary.get("counts", {})
        total = int(summary.get("total", 0))
        kpi_cards(total, counts)

        st.markdown("### Global Feature Importance")
        st.caption(
            "These values show which features influence the model overall, not causes of student outcomes."
        )
        try:
            with st.spinner("Loading global feature importance…"):
                importance = client.global_feature_importance("student-outcome-v0.2.0")
            model_version = importance.get("model_version_id", "Not available")
            st.caption(f"Model version: {model_version}")
            st.markdown("#### Most Influential Features")
            global_feature_importance_chart(importance)
        except APIError as exc:
            if exc.status_code == 401:
                show_api_error(exc, "load global feature importance")
            else:
                st.info("Global feature importance is currently unavailable for this model.")

        st.markdown("### Student outcomes")
        donut_col, bar_col = st.columns(2)
        with donut_col:
            st.subheader("Outcome distribution")
            outcome_chart(counts)
        with bar_col:
            st.subheader("Outcome counts")
            outcome_bar_chart(counts)
    except APIError as exc:
        show_api_error(exc, "load dashboard outcomes")
elif page == "Student List":
    page_heading(
        "Student List",
        "Search and filter the synthetic student records available to your account.",
        "STUDENT RECORDS",
    )
    try:
        if "available_courses" not in st.session_state:
            with st.spinner("Loading available courses from student records…"):
                first_course_page = client.list_students(page=1, page_size=100)
                available_courses = {
                    item["course"]
                    for item in first_course_page.get("items", [])
                    if item.get("course") is not None and str(item.get("course")).strip()
                }
                for course_page in range(2, int(first_course_page.get("total_pages", 0)) + 1):
                    course_result = client.list_students(page=course_page, page_size=100)
                    available_courses.update(
                        item["course"]
                        for item in course_result.get("items", [])
                        if item.get("course") is not None and str(item.get("course")).strip()
                    )
                st.session_state.available_courses = sorted(available_courses, key=lambda value: str(value))

        course_choices = st.session_state.available_courses
        saved_filters = st.session_state.applied_student_filters
        with st.form("student_filters"):
            search_value = st.text_input(
                "Search by student ID or name",
                value=saved_filters["search"],
                placeholder="e.g. STU0001 or Student 0001",
                key="student_search_input",
            )
            course_options = ["All courses", *course_choices]
            saved_course = saved_filters["course"]
            course_index = course_options.index(saved_course) if saved_course in course_options else 0
            course_value = st.selectbox("Course", course_options, index=course_index, key="student_course_input")
            outcome_options = ["All", "Dropout", "Enrolled", "Graduate"]
            saved_outcome = saved_filters["outcome"]
            outcome_index = outcome_options.index(saved_outcome) if saved_outcome in outcome_options else 0
            outcome_value = st.selectbox("Outcome", outcome_options, index=outcome_index, key="student_outcome_input")
            filters_submitted = st.form_submit_button("Apply filters", type="primary")
        if filters_submitted:
            st.session_state.applied_student_filters = {
                "search": search_value.strip(),
                "course": None if course_value == "All courses" else course_value,
                "outcome": None if outcome_value == "All" else outcome_value,
            }
            st.session_state.students_current_page = 1

        filters = st.session_state.applied_student_filters
        with st.spinner("Loading matching student records…"):
            result = client.list_students(
                page=st.session_state.students_current_page,
                page_size=20,
                search=filters["search"] or None,
                course=filters["course"],
                outcome=filters["outcome"],
            )
        actual_page = int(result.get("page", 1))
        total_pages = int(result.get("total_pages", 0))
        total_matches = int(result.get("total", 0))
        st.session_state.students_current_page = actual_page
        st.markdown(f"**{total_matches:,} matching student{'s' if total_matches != 1 else ''}**")

        items = result.get("items", [])
        if not items:
            st.info("No students match these filters. Try changing the search text or filters.")
        else:
            header = st.columns([1.2, 2.2, 1.4, 1.2, 1.2])
            for column, label in zip(header, ["Student ID", "Student Name", "Course", "Outcome", "Profile"]):
                column.markdown(f"**{label}**")
            st.divider()
            for item in items:
                row = st.columns([1.2, 2.2, 1.4, 1.2, 1.2])
                row[0].write(item.get("student_id", ""))
                row[1].write(item.get("synthetic_name", ""))
                row[2].write(item.get("course") or "—")
                row[3].write(item.get("outcome") or "—")
                row[4].button(
                    "View Profile",
                    key=f"view_profile_{item['student_id']}",
                    on_click=navigate_to_profile,
                    args=(item["student_id"],),
                    use_container_width=True,
                )

        previous_col, page_col, next_col = st.columns([1, 2, 1])
        previous_col.button(
            "← Previous",
            type="primary",
            disabled=actual_page <= 1,
            on_click=change_student_page,
            args=(-1,),
            use_container_width=True,
        )
        page_col.markdown(
            f"<div style='text-align:center;padding:.5rem'>Page {actual_page} of {max(total_pages, 1)}</div>",
            unsafe_allow_html=True,
        )
        next_col.button(
            "Next →",
            type="primary",
            disabled=actual_page >= total_pages,
            on_click=change_student_page,
            args=(1,),
            use_container_width=True,
        )
    except APIError as exc:
        show_api_error(exc, "load student records")
elif page == "Student Profile":
    student_id = st.session_state.selected_student_id
    st.button("← Back to Student List", on_click=navigate_to_students)
    if not student_id:
        page_heading("Student Profile", "Select a student from the Student List to view their profile.", "STUDENT RECORDS")
        st.info("No student has been selected yet.")
    else:
        try:
            with st.spinner("Loading student profile…"):
                profile = client.student_profile(student_id)

            display_name = profile.get("synthetic_name") or "Name not available"
            display_id = profile.get("student_id") or student_id
            page_heading(display_name, f"Student ID: {display_id}", "STUDENT PROFILE")
            summary_cols = st.columns(2)
            summary_cols[0].metric("Course", profile.get("course") or "Not available")
            summary_cols[1].metric("Actual outcome", profile.get("outcome") or "Not available")

            features = profile.get("features")
            features = features if isinstance(features, dict) else {}
            display_feature_section(
                "Demographic Information",
                [
                    ("Gender", "Gender"),
                    ("Age at enrollment", "Age at enrollment"),
                    ("Nationality", "Nacionality"),
                    ("Marital Status", "Marital status"),
                ],
                features,
            )
            display_feature_section(
                "Enrollment Information",
                [
                    ("Application mode", "Application mode"),
                    ("Application order", "Application order"),
                    ("Previous qualification", "Previous qualification"),
                    ("Previous qualification grade", "Previous qualification (grade)"),
                    ("Admission grade", "Admission grade"),
                    ("Daytime/evening attendance", "Daytime/evening attendance"),
                ],
                features,
            )
            display_feature_section(
                "Academic Performance",
                [
                    ("First semester curricular units enrolled", "Curricular units 1st sem (enrolled)"),
                    ("First semester approved units", "Curricular units 1st sem (approved)"),
                    ("First semester grade", "Curricular units 1st sem (grade)"),
                    ("Second semester curricular units enrolled", "Curricular units 2nd sem (enrolled)"),
                    ("Second semester approved units", "Curricular units 2nd sem (approved)"),
                    ("Second semester grade", "Curricular units 2nd sem (grade)"),
                ],
                features,
            )
        except APIError as exc:
            show_api_error(exc, "load this student profile")
elif page == "Student Prediction":
    page_heading(
        "Student Prediction",
        "Generate an academic outcome prediction for a selected student.",
        "STUDENT SUCCESS SUPPORT",
    )
    st.info(
        "This prediction is intended to support academic advisors in identifying students who may benefit from additional support. "
        "It is not a definitive assessment and must not be used as an automatic decision about a student. "
        "Advisors should consider individual circumstances and other relevant information."
    )
    try:
        with st.spinner("Loading student records..."):
            prediction_students = client.list_students(page=1, page_size=100)
            prediction_items = list(prediction_students.get("items", []))
            for course_page in range(2, int(prediction_students.get("total_pages", 0)) + 1):
                prediction_items.extend(client.list_students(page=course_page, page_size=100).get("items", []))

        student_by_id = {item["student_id"]: item for item in prediction_items if item.get("student_id")}
        student_ids = list(student_by_id)
        if not student_ids:
            st.info("No student records are available for prediction.")
        else:
            selected_student_id = st.selectbox(
                "Student ID",
                [None, *student_ids],
                index=0,
                format_func=lambda value: (
                    "All Students" if value is None else
                    f"{value} - {student_by_id[value].get('synthetic_name', 'Name not available')}"
                ),
                key="prediction_student_selector",
            )
            st.session_state.prediction_student_id = selected_student_id

            if selected_student_id is None:
                st.info("Choose a student to view their details or generate a prediction. The session history table remains available below.")
            else:
                selected_student = student_by_id.get(selected_student_id)
                if selected_student is None:
                    st.warning("Select a valid student record before requesting a prediction.")
                else:
                    saved_history: list[dict[str, object]] = []
                    try:
                        with st.spinner("Loading saved prediction history..."):
                            api_history = client.student_prediction_history(selected_student_id)
                            saved_history = api_history if isinstance(api_history, list) else []
                        if isinstance(saved_history, list):
                            remember_prediction_history(list(reversed(saved_history)), st.session_state.user.get("id"))
                    except APIError as exc:
                        show_api_error(exc, "load this student's prediction history")

                    try:
                        with st.spinner("Loading student information..."):
                            profile = client.student_profile(selected_student_id)
                        features = profile.get("features") if isinstance(profile.get("features"), dict) else {}
                        age = features.get("Age at enrollment")
                        previous_grade = features.get("Previous qualification (grade)")
                        first_semester_grade = features.get("Curricular units 1st sem (grade)")
                        attendance_code = features.get("Daytime/evening attendance")
                        attendance = "Daytime" if attendance_code == 1 else "Evening" if attendance_code == 0 else "Not available"
                        st.markdown("#### Student information")
                        student_cols = st.columns(2)
                        student_cols[0].metric("Age at enrollment", f"{age:g}" if isinstance(age, (int, float)) else "Not available")
                        student_cols[1].metric("Course", selected_student.get("course") or "Not available")
                        student_cols[0].metric("Previous qualification grade", f"{previous_grade:g} / 20" if isinstance(previous_grade, (int, float)) else "Not available")
                        student_cols[1].metric("Attendance schedule", attendance)
                        student_cols[0].caption(
                            f"First semester grade: {first_semester_grade:g}" if isinstance(first_semester_grade, (int, float)) else "First semester grade: Not available"
                        )
                    except APIError as exc:
                        show_api_error(exc, "load student information")

                    latest_prediction = None
                    if st.session_state.user.get("role") == "Advisor":
                        if st.button("Generate Prediction", key="request_student_prediction", type="primary", use_container_width=True):
                            try:
                                with st.spinner("Generating prediction with the evaluated model..."):
                                    latest_prediction = client.request_student_prediction(selected_student_id)
                                if isinstance(latest_prediction, dict):
                                    st.session_state.latest_prediction = latest_prediction
                                    remember_prediction_history([latest_prediction], st.session_state.user.get("id"))
                                    st.success("Prediction generated and saved.")
                                else:
                                    st.error("The API returned an incomplete prediction response.")
                            except APIError as exc:
                                show_api_error(exc, "generate a prediction for this student")

                    st.markdown("### Prediction Results")
                    latest_prediction = st.session_state.get("latest_prediction")
                    if latest_prediction and latest_prediction.get("student_id") == selected_student_id:
                        latest_saved = next(
                            (
                                item for item in saved_history
                                if item.get("prediction_id") == latest_prediction.get("prediction_id")
                            ),
                            None,
                        )
                        if latest_saved is not None:
                            latest_prediction = latest_saved
                            st.session_state.latest_prediction = latest_saved
                        prediction_result(latest_prediction)
                        prediction_review_summary(latest_prediction)
                        prediction_explanation(latest_prediction)
                        if latest_prediction.get("decision_support_notice"):
                            st.caption(latest_prediction["decision_support_notice"])
                    else:
                        st.info("Press Generate Prediction to request and display a prediction for this student.")

                    st.markdown("### Prediction Review")
                    render_prediction_review(client, saved_history)
                    render_follow_up_workflow(client, selected_student_id, saved_history)
        history_title, clear_col = st.columns([4, 1])
        history_title.markdown("### Prediction History")
        if selected_student_id is None:
            clear_history = clear_col.button(
                "Clear session history",
                key="clear_prediction_history",
                disabled=not any(st.session_state.get("prediction_history_cache", {}).values()),
            )
            if clear_history:
                st.session_state.prediction_history_cache = {}
                st.session_state.prediction_history_next_order = 0
                st.session_state.pop("latest_prediction", None)
                st.success("Current-session prediction history cleared.")
        else:
            clear_col.caption("Showing saved history for the selected student.")

        cached_history = [
            prediction
            for student_predictions in st.session_state.get("prediction_history_cache", {}).values()
            for prediction in student_predictions
        ]
        if selected_student_id is not None:
            cached_history = [
                prediction for prediction in cached_history
                if prediction.get("student_id") == selected_student_id
            ]
        cached_history.sort(key=lambda item: item.get("_session_order", 0))
        if cached_history:
            history_rows = []
            for row_number, prediction in enumerate(cached_history, start=1):
                student_id = prediction.get("student_id")
                student_name = student_by_id.get(student_id, {}).get("synthetic_name") or "Name unavailable"
                outcome = prediction.get("predicted_outcome")
                review = prediction.get("review")
                review = review if isinstance(review, dict) else {}
                human_outcome = review.get("human_reviewed_outcome")
                review_action = review.get("action", "Pending")
                history_rows.append({
                    "": row_number,
                    "Student ID": f"{student_id} - {student_name}",
                    "Original model prediction": outcome if isinstance(outcome, str) and outcome.strip() else "Not available",
                    "Review action": review_action,
                    "Human-reviewed outcome": (
                        human_outcome if isinstance(human_outcome, str)
                        else "None (dismissed)" if review_action == "Dismissed"
                        else "—"
                    ),
                })
            history_frame = pd.DataFrame(
                history_rows,
                columns=["", "Student ID", "Original model prediction", "Review action", "Human-reviewed outcome"],
            )
            history_style = (
                history_frame.style
                .set_properties(**{
                    "background-color": "#ffffff",
                    "color": "#000000",
                    "border": "1px solid #000000",
                })
                .set_table_styles([
                    {"selector": "table", "props": [("width", "100%"), ("border-collapse", "collapse"), ("border", "1px solid #000000"), ("border-radius", "0")]},
                    {"selector": "th", "props": [("background-color", "#ffffff"), ("color", "#000000"), ("border", "1px solid #000000"), ("border-radius", "0"), ("font-size", "1.05rem"), ("font-weight", "bold"), ("text-align", "center")]},
                    {"selector": "td", "props": [("border", "1px solid #000000"), ("border-radius", "0"), ("text-align", "center")]},
                    {"selector": "td.col0", "props": [("text-align", "center"), ("font-size", "0.9rem"), ("font-weight", "bold")]},
                ])
                .hide(axis="index")
            )
            st.table(history_style)
        else:
            if selected_student_id is not None:
                st.info("No saved predictions are available for this student yet.")
            else:
                st.info("Select a student to load saved prediction history. Predictions generated this session appear here when no student is selected.")
    except APIError as exc:
        show_api_error(exc, "load students for prediction")
