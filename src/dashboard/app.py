"""Streamlit login, dashboard, student list, and profile views."""
from __future__ import annotations

import pandas as pd
import streamlit as st

from src.dashboard.api_client import APIClient, APIError, DEFAULT_API_BASE_URL
from src.dashboard.components import (
    apply_theme,
    decision_support_notice,
    kpi_cards,
    outcome_bar_chart,
    outcome_chart,
    page_heading,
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
    st.rerun()


def return_to_login() -> None:
    st.session_state.access_token = None
    st.session_state.user = None
    st.session_state.selected_student_id = None
    st.session_state.current_page = "Dashboard"
    st.session_state.pop("available_courses", None)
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
        "Request and review model estimates for a student record.",
        "STUDENT SUCCESS SUPPORT",
    )
    st.info(
        "This prediction is intended to support academic advisors in identifying students who may benefit from additional support. "
        "It is not a definitive assessment and must not be used as an automatic decision about a student. "
        "Advisors should consider individual circumstances and other relevant information."
    )
    try:
        with st.spinner("Loading student records…"):
            prediction_students = client.list_students(page=1, page_size=100)
            prediction_items = list(prediction_students.get("items", []))
            for course_page in range(2, int(prediction_students.get("total_pages", 0)) + 1):
                prediction_items.extend(client.list_students(page=course_page, page_size=100).get("items", []))

        if not prediction_items:
            st.info("No student records are available for prediction.")
        else:
            student_by_id = {item["student_id"]: item for item in prediction_items if item.get("student_id")}
            student_ids = list(student_by_id)
            saved_prediction_id = st.session_state.get("prediction_student_id")
            selected_index = student_ids.index(saved_prediction_id) if saved_prediction_id in student_ids else 0
            selected_student_id = st.selectbox(
                "Select student",
                student_ids,
                index=selected_index,
                format_func=lambda value: f"{value} — {student_by_id[value].get('synthetic_name', 'Name not available')}",
                key="prediction_student_selector",
            )
            st.session_state.prediction_student_id = selected_student_id
            selected_student = student_by_id.get(selected_student_id)
            if not selected_student_id or selected_student is None:
                st.warning("Select a valid student record before requesting a prediction.")
            else:
                st.caption(
                    f"Course: {selected_student.get('course') or 'Not available'} · "
                    f"Actual outcome: {selected_student.get('outcome') or 'Not available'}"
                )
                if st.session_state.user.get("role") == "Advisor":
                    if st.button("Predict", key="request_student_prediction", type="primary", use_container_width=True):
                        try:
                            with st.spinner("Requesting prediction from the model service…"):
                                created_prediction = client.request_student_prediction(selected_student_id)
                            st.success("Prediction received and saved.")
                            notice = created_prediction.get("decision_support_notice")
                            if notice:
                                st.info(notice)
                            st.session_state.latest_prediction = created_prediction
                        except APIError as exc:
                            if exc.status_code == 503:
                                st.warning(f"A prediction is currently unavailable. {exc}")
                            else:
                                show_api_error(exc, "request a prediction for this student")

                history_heading, refresh_col = st.columns([4, 1])
                history_heading.markdown("### Prediction history")
                refresh_history = refresh_col.button(
                    "↻ Refresh",
                    key=f"refresh_prediction_history_{selected_student_id}",
                    use_container_width=True,
                )
                try:
                    with st.spinner("Refreshing prediction history…" if refresh_history else "Loading prediction history…"):
                        history = client.student_prediction_history(selected_student_id)
                    latest_prediction = st.session_state.get("latest_prediction")
                    if latest_prediction and latest_prediction.get("student_id") == selected_student_id:
                        history = [latest_prediction, *[
                            item for item in history
                            if item.get("prediction_id") != latest_prediction.get("prediction_id")
                        ]]
                    history = sorted(
                        history,
                        key=lambda item: item.get("generated_at") if isinstance(item.get("generated_at"), str) else "",
                        reverse=True,
                    )
                    if not history:
                        st.info("No prediction history is available for this student yet.")
                    for index, prediction in enumerate(history, start=1):
                        timestamp = prediction.get("generated_at")
                        label = timestamp if isinstance(timestamp, str) and timestamp.strip() else f"Prediction {index} · timestamp unavailable"
                        with st.expander(label, expanded=index == 1):
                            prediction_result(prediction)
                            if prediction.get("explanation_factors"):
                                st.caption("Explanation factors")
                                st.json(prediction["explanation_factors"])
                except APIError as exc:
                    show_api_error(exc, "load prediction history")
    except APIError as exc:
        show_api_error(exc, "load students for prediction")
