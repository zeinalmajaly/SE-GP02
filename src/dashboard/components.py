"""Reusable Streamlit presentation helpers."""
from __future__ import annotations

from collections.abc import Mapping
from datetime import datetime
from math import isfinite
from typing import Any

import pandas as pd
import plotly.express as px
import streamlit as st

OUTCOME_COLORS = {"Dropout": "#f2b3a5", "Enrolled": "#f4d68e", "Graduate": "#a5d8c7"}



def apply_theme() -> None:
    st.markdown(
        """<style>
        .stApp { background: #ffffff; color: #182230; }
        [data-testid="stSidebar"] { background: #172c4a; border-right: 1px solid #233c5e; }
        [data-testid="stSidebar"] * { color: #f3f6fb !important; }
        [data-testid="stSidebar"] [data-testid="stTextInput"] input { color: #ffffff !important; -webkit-text-fill-color: #ffffff !important; background: #222222 !important; }
        [data-testid="stSidebar"] [data-testid="stTextInput"] label,
        [data-testid="stSidebar"] [data-testid="stTextInput"] label * { color: #f3f6fb !important; }

        /* Main form values use dark text on Streamlit's light input surfaces. */
        [data-testid="stTextInput"] input,
        [data-testid="stSelectbox"] input[role="combobox"],
        [data-testid="stSelectbox"] [role="combobox"],
        .st-key-student_course_input input,
        .st-key-student_outcome_input input {
            color: #ffffff !important;
            -webkit-text-fill-color: #ffffff !important;
            opacity: 1 !important;
        }
        [data-testid="stSelectbox"] [data-baseweb="select"] > div > div > div:first-child {
            color: #ffffff !important;
            -webkit-text-fill-color: #ffffff !important;
        }
        [data-testid="stSelectbox"] [role="option"],
        [data-testid="stSelectbox"] [role="listbox"] *,
        [data-testid="stSelectboxVirtualDropdown"] * {
            color: #ffffff !important;
            -webkit-text-fill-color: #ffffff !important;
        }

        [data-testid="stSelectbox"] input::placeholder,
        [data-testid="stTextInput"] input::placeholder {
            color: #ffffff !important;
            -webkit-text-fill-color: #ffffff !important;
            -webkit-text-stroke: 0 !important;
            text-shadow: none !important;
            opacity: 1 !important;
        }

        [data-testid="stTextInput"] label, [data-testid="stSelectbox"] label,
        [data-testid="stTextInput"] label *, [data-testid="stSelectbox"] label * { color: #ffffff !important; }

        [data-testid="stSidebar"] [data-testid="stRadio"] label { background: transparent; border-radius: 8px; padding: .25rem .45rem; }
        [data-testid="stSidebar"] [data-testid="stRadio"] label:hover { background: #284568; }
        [data-testid="stSidebar"] [data-testid="stRadio"] label p { color: #f3f6fb !important; }

        [data-testid="InputInstructions"] { display: none !important; }
        .stButton > button, div[data-testid="stFormSubmitButton"] button { background: #183b63; color: #ffffff; border: 1px solid #183b63; border-radius: 9px; min-height: 2.55rem; }
        .stButton > button:hover, div[data-testid="stFormSubmitButton"] button:hover { background: #285c8d; color: #ffffff; border-color: #285c8d; }

        div[data-testid="stButton"] button[kind="primary"] { background: #dcecf9 !important; color: #172c4a !important; border-color: #a9c9e6 !important; }
        div[data-testid="stButton"] button[kind="primary"]:hover { background: #c7e0f4 !important; color: #10233d !important; border-color: #80add3 !important; }
        div[data-testid="stButton"] button[kind="primary"]:focus-visible { outline: 3px solid #4386c6 !important; outline-offset: 2px; }
        div[data-testid="stButton"] button[kind="primary"]:disabled { background: #edf1f5 !important; color: #536579 !important; border-color: #cbd5df !important; opacity: 1 !important; cursor: not-allowed; }

        .dashboard-kicker { color: #2f6f9f; font-size: .78rem; font-weight: 700; letter-spacing: .11em; text-transform: uppercase; }
        .dashboard-title { color: #172c4a; font-size: 2rem; font-weight: 750; margin: .15rem 0 .35rem; }
        .dashboard-subtitle { color: #617087; margin-bottom: 1.5rem; }

        .metric-card { border: 1px solid #dce7f2; background: #fff; border-radius: 14px; padding: 1.05rem 1.15rem; min-height: 118px; box-shadow: 0 3px 12px #172c4a0a; }
        .metric-label { color: #64748b; font-size: .84rem; }
        .metric-value { color: #172c4a; font-size: 1.7rem; font-weight: 750; margin-top: .3rem; }
        .metric-detail { color: #2f6f9f; font-size: .82rem; font-weight: 600; margin-top: .15rem; }

        .login-brand { text-align: center; color: #172c4a; font-size: 1.65rem; font-weight: 750; letter-spacing: -.02em; margin-bottom: .25rem; }
        .login-caption { text-align: center; color: #64748b; margin-bottom: 1.4rem; }

        div[data-testid="stForm"] { border: 0; }

        /* Make student profile metric labels and values readable */
        [data-testid="stMetric"],
        [data-testid="stMetric"] * {
            color: #172c4a !important;
            -webkit-text-fill-color: #172c4a !important;
            opacity: 1 !important;
        }

        [data-testid="stMetricLabel"],
        [data-testid="stMetricValue"],
        [data-testid="stMetricLabel"] *,
        [data-testid="stMetricValue"] * {
            color: #000000 !important;
            -webkit-text-fill-color: #000000 !important;
            opacity: 1 !important;
        }


        </style>""",
        unsafe_allow_html=True,
    )



def page_heading(title: str, subtitle: str, section: str = "STUDENT SUCCESS") -> None:
    st.markdown(
        f'<div class="dashboard-kicker">{section}</div><div class="dashboard-title">{title}</div><div class="dashboard-subtitle">{subtitle}</div>',
        unsafe_allow_html=True,
    )


def kpi_cards(total: int, counts: Mapping[str, int]) -> None:
    cards = (
        ("Total Students", total, None),
        ("Dropout Students", int(counts.get("Dropout", 0)), "Dropout"),
        ("Enrolled Students", int(counts.get("Enrolled", 0)), "Enrolled"),
        ("Graduated Students", int(counts.get("Graduate", 0)), "Graduate"),
    )
    columns = st.columns(4)
    for column, (label, count, outcome) in zip(columns, cards):
        if outcome is None:
            detail = "Cohort total"
        else:
            percentage = count / total * 100 if total > 0 else 0.0
            detail = f"{percentage:.1f}% of students"
        column.markdown(
            f'<div class="metric-card"><div class="metric-label">{label}</div>'
            f'<div class="metric-value">{count:,}</div><div class="metric-detail">{detail}</div></div>',
            unsafe_allow_html=True,
        )


def _outcome_data(counts: Mapping[str, int]) -> pd.DataFrame:
    data = pd.DataFrame(
        [{"Outcome": name, "Students": int(counts.get(name, 0))} for name in OUTCOME_COLORS]
    )
    total = int(data["Students"].sum())
    data["Share"] = data["Students"].map(lambda count: count / total * 100 if total else 0.0)
    return data




def _apply_chart_contrast(fig: Any) -> None:
    """Use explicit high-contrast text and surfaces for Plotly charts."""
    fig.update_layout(
        paper_bgcolor="#ffffff",
        plot_bgcolor="#ffffff",
        font=dict(family="Arial, sans-serif", size=13, color="#000000"),
        title_font=dict(family="Arial, sans-serif", size=18, color="#000000"),
        legend=dict(font=dict(color="#000000", size=12), title_font=dict(color="#000000", size=12)),
        hoverlabel=dict(bgcolor="#ffffff", font=dict(color="#000000")),
    )
    fig.update_traces(textfont=dict(color="#000000", size=13))


def outcome_chart(counts: Mapping[str, int]) -> None:
    """Show actual outcome counts and each outcome's share of the API total."""
    data = _outcome_data(counts)
    if int(data["Students"].sum()) == 0:
        st.info("There are no outcome records to chart yet.")
        return
    fig = px.pie(
        data,
        names="Outcome",
        values="Students",
        hole=.62,
        color="Outcome",
        color_discrete_map=OUTCOME_COLORS,
        custom_data=["Share"],
    )
    fig.update_traces(
        texttemplate="%{value:,}<br>%{percent}",
        textposition="inside",
        hovertemplate="%{label}<br>Students: %{value:,}<br>Share: %{customdata[0]:.1f}%<extra></extra>",
        marker_line_color="white",
        marker_line_width=3,
    )
    fig.update_layout(
        title="Student Outcome Distribution",
        showlegend=True,
        legend_title_text="Outcome",
        margin=dict(t=55, b=10, l=10, r=10),
        height=360,
        autosize=True,
        paper_bgcolor="#ffffff",
    )
    _apply_chart_contrast(fig)
    st.plotly_chart(fig, use_container_width=True, config={"displayModeBar": False, "responsive": True})


def outcome_bar_chart(counts: Mapping[str, int]) -> None:
    """Compare actual outcome counts and expose the corresponding percentage."""
    data = _outcome_data(counts)
    fig = px.bar(
        data,
        x="Outcome",
        y="Students",
        color="Outcome",
        color_discrete_map=OUTCOME_COLORS,
        category_orders={"Outcome": ["Dropout", "Enrolled", "Graduate"]},
        custom_data=["Share"],
    )
    fig.update_traces(
        texttemplate="%{y:,}",
        textposition="outside",
        cliponaxis=False,
        hovertemplate="%{x}<br>Students: %{y:,}<br>Share: %{customdata[0]:.1f}%<extra></extra>",
    )
    fig.update_layout(
        title="Student Counts by Outcome",
        showlegend=True,
        legend_title_text="Outcome",
        xaxis_title="Outcome",
        yaxis_title="Students",
        margin=dict(t=55, b=10, l=10, r=10),
        height=360,
        autosize=True,
        paper_bgcolor="#ffffff",
        plot_bgcolor="#ffffff",
    )
    fig.update_xaxes(title_font=dict(color="#172c4a"), tickfont=dict(color="#000000"), linecolor="#aebdcd")
    fig.update_yaxes(rangemode="tozero", gridcolor="#000000", title_font=dict(color="#000000"), tickfont=dict(color="#000000"), linecolor="#000000")
    _apply_chart_contrast(fig)
    st.plotly_chart(fig, use_container_width=True, config={"displayModeBar": False, "responsive": True})


def global_feature_importance_chart(result: Mapping[str, Any]) -> None:
    """Render the API's global SHAP ranking as an interactive horizontal chart."""
    raw_features = result.get("features")
    if not isinstance(raw_features, list):
        st.info("Global feature importance is not available for this model yet.")
        return

    features = [
        item for item in raw_features
        if isinstance(item, Mapping)
        and isinstance(item.get("feature_name"), str)
        and isinstance(item.get("mean_absolute_contribution"), (int, float))
        and not isinstance(item.get("mean_absolute_contribution"), bool)
        and isfinite(float(item.get("mean_absolute_contribution")))
    ]
    features.sort(key=lambda item: -float(item["mean_absolute_contribution"]))
    if not features:
        st.info("Global feature importance is not available for this model yet.")
        return

    data = pd.DataFrame(
        {
            "Feature": [item["feature_name"] for item in features],
            "Mean absolute SHAP contribution": [
                float(item["mean_absolute_contribution"]) for item in features
            ],
        }
    )
    fig = px.bar(
        data,
        x="Mean absolute SHAP contribution",
        y="Feature",
        orientation="h",
        custom_data=["Mean absolute SHAP contribution"],
    )
    fig.update_traces(
        marker_color="#3977b8",
        text=data["Mean absolute SHAP contribution"].map(lambda value: f"{value:.4f}"),
        textposition="outside",
        cliponaxis=False,
        hovertemplate="%{y}<br>Importance score: %{x:.6f}<extra></extra>",
    )
    fig.update_layout(
        title="Global Feature Importance",
        title_x=0.01,
        showlegend=False,
        xaxis_title="Overall Model Importance (average contribution score)",
        yaxis_title=None,
        margin=dict(t=55, b=45, l=270, r=90),
        height=max(420, 35 * len(features) + 100),
    )
    fig.update_yaxes(
        categoryorder="array",
        categoryarray=list(reversed(data["Feature"].tolist())),
        tickfont=dict(size=11, color="#000000"),
    )
    fig.update_xaxes(rangemode="tozero", gridcolor="#dce7f2")
    _apply_chart_contrast(fig)
    fig.update_layout(title_font=dict(color="#000000"))
    fig.update_xaxes(tickfont=dict(color="#000000"), title_font=dict(color="#000000"))
    fig.update_yaxes(tickfont=dict(color="#000000"), title_font=dict(color="#000000"))
    fig.update_traces(textfont=dict(color="#000000"))
    st.plotly_chart(fig, use_container_width=True, config={"displayModeBar": False, "responsive": True})


def students_table(items: list[dict[str, Any]]) -> None:
    if not items:
        st.info("No student records match these filters.")
        return
    frame = pd.DataFrame(items).rename(columns={
        "student_id": "Student ID", "synthetic_name": "Student", "course": "Course", "outcome": "Outcome"
    })
    st.dataframe(frame, use_container_width=True, hide_index=True)


def decision_support_notice() -> None:
    st.info("Outcome information is for human review and decision support. It is not an automatic decision about any student.")


def prediction_result(prediction: Mapping[str, Any]) -> None:
    """Render backend prediction values using the dashboard chart styling."""
    outcome = prediction.get("predicted_outcome")
    outcome = outcome.strip() if isinstance(outcome, str) and outcome.strip() else "Outcome unavailable"
    probabilities = prediction.get("probabilities")
    probabilities = probabilities if isinstance(probabilities, Mapping) else {}
    outcomes = ("Dropout", "Enrolled", "Graduate")

    with st.container(border=True):
        st.caption("ORIGINAL MODEL PREDICTION")
        st.subheader(outcome)
        probability_cols = st.columns(3)
        valid_probabilities: list[tuple[str, float]] = []
        for column, label in zip(probability_cols, outcomes):
            value = probabilities.get(label)
            if isinstance(value, (int, float)) and not isinstance(value, bool) and pd.notna(value) and 0 <= value <= 1:
                probability = float(value)
                valid_probabilities.append((label, probability))
                column.metric(label, f"{probability:.1%}")
            else:
                column.metric(label, "Not available")

        if valid_probabilities:
            chart_data = pd.DataFrame(valid_probabilities, columns=["Outcome", "Probability"])
            fig = px.bar(
                chart_data,
                x="Outcome",
                y="Probability",
                color="Outcome",
                color_discrete_map=OUTCOME_COLORS,
                category_orders={"Outcome": list(outcomes)},
                text=chart_data["Probability"].map(lambda value: f"{value: .1%}"),
            )
            fig.update_traces(
                textposition="outside",
                cliponaxis=False,
                hovertemplate="%{x}<br>Probability: %{y:.1%}<extra></extra>",
            )
            fig.update_layout(
                title="Outcome probabilities",
                showlegend=False,
                xaxis_title=None,
                yaxis_title="Probability",
                yaxis=dict(range=[0, 1], tickformat=".0%", gridcolor="#BEBEBE", linecolor="#BEBEBE"),
                margin=dict(t=50, b=10, l=10, r=10),
                height=280,
            )
            _apply_chart_contrast(fig)
            fig.update_layout(
                font=dict(family="Arial, sans-serif", color="#000000"),
                title_font=dict(family="Arial, sans-serif", color="#000000"),
                hoverlabel=dict(bgcolor="#ffffff", font=dict(color="#000000")),
            )
            fig.update_xaxes(tickfont=dict(color="#000000"), title_font=dict(color="#000000"))
            fig.update_yaxes(tickfont=dict(color="#000000"), title_font=dict(color="#000000"))
            fig.update_traces(textfont=dict(color="#000000"))
            st.plotly_chart(fig, use_container_width=True, config={"displayModeBar": False, "responsive": True})
        else:
            st.info("The API response did not include valid outcome probabilities to chart.")

        model_version = prediction.get("model_version_id")
        model_version = model_version.strip() if isinstance(model_version, str) and model_version.strip() else "Not available"
        generated_at = prediction.get("generated_at")
        try:
            prediction_date = datetime.fromisoformat(generated_at.replace("Z", "+00:00")).strftime("%d/%m/%Y")
        except (AttributeError, ValueError):
            prediction_date = "Not available"
        details = st.columns(2)
        details[0].caption(f"Model version: {model_version}")
        details[1].caption(f"Prediction timestamp: {prediction_date}")


def prediction_review_summary(prediction: Mapping[str, Any]) -> None:
    """Show the separate Advisor review without relabeling the original prediction."""
    review = prediction.get("review")
    st.markdown("#### Advisor Review")
    if not isinstance(review, Mapping):
        st.info("Human review: Pending. The original model prediction is shown above.")
        return

    action = review.get("action")
    action = action if isinstance(action, str) else "Unavailable"
    reviewed_outcome = review.get("human_reviewed_outcome")
    if isinstance(reviewed_outcome, str) and reviewed_outcome.strip():
        outcome_label = reviewed_outcome
    elif action == "Dismissed":
        outcome_label = "None (dismissed)"
    else:
        outcome_label = "Unavailable"
    review_reason = review.get("reason")

    review_columns = st.columns(2)
    review_columns[0].metric("Review action", action)
    review_columns[1].metric("Human-reviewed outcome", outcome_label)
    if isinstance(review_reason, str) and review_reason.strip():
        st.caption(f"Advisor reason: {review_reason}")
    st.caption("The model prediction and its probabilities remain unchanged by this review.")


def prediction_explanation(prediction: Mapping[str, Any]) -> None:
    """Render the saved SHAP factors returned with a prediction."""
    predicted_outcome = prediction.get("predicted_outcome")
    predicted_outcome = (
        predicted_outcome.strip()
        if isinstance(predicted_outcome, str) and predicted_outcome.strip()
        else "predicted outcome"
    )
    st.markdown("### Why This Prediction?")
    st.markdown("#### Model Explanation")
    st.caption(
        "SHAP's tree-path explanation compares this student's details with the model's expected "
        "value. Each contribution shows how one feature shifts the model's predicted outcome "
        "probability from that baseline."
    )
    st.caption("Neither explanation proves that a feature causes a student to drop out or graduate.")

    factors = prediction.get("explanation_factors")
    if not isinstance(factors, list) or not factors:
        st.info("An explanation is not available for this prediction yet.")
        return

    valid_factors = [
        factor for factor in factors
        if isinstance(factor, Mapping)
        and isinstance(factor.get("feature_name"), str)
        and isinstance(factor.get("contribution"), (int, float))
        and not isinstance(factor.get("contribution"), bool)
        and isfinite(float(factor.get("contribution")))
    ]
    valid_factors.sort(key=lambda factor: -abs(float(factor["contribution"])))
    if not valid_factors:
        st.info("An explanation is not available for this prediction yet.")
        return

    groups = (
        ("Factors Increasing the Predicted Probability", [f for f in valid_factors if f["contribution"] > 0]),
        ("Factors Decreasing the Predicted Probability", [f for f in valid_factors if f["contribution"] < 0]),
        ("No Change in Predicted Probability", [f for f in valid_factors if f["contribution"] == 0]),
    )
    for title, group in groups:
        if not group and title == "No Change in Predicted Probability":
            continue
        group.sort(key=lambda factor: (-abs(float(factor["contribution"])), factor["feature_name"]))
        st.markdown(f"#### {title}")
        if not group:
            st.caption("No features in this group for this prediction.")
            continue

        for factor in group:
            contribution = float(factor["contribution"])
            percentage_points = contribution * 100
            raw_value = factor.get("feature_value")
            if raw_value is None or (isinstance(raw_value, float) and pd.isna(raw_value)):
                feature_value = "Not available"
            elif isinstance(raw_value, float) and raw_value.is_integer():
                feature_value = f"{raw_value:.0f}"
            else:
                feature_value = str(raw_value)

            with st.container(border=True):
                feature_col, contribution_col, direction_col = st.columns([2, 1, 2])
                feature_col.markdown(f"**{factor['feature_name']}**")
                feature_col.caption(f"Feature Value: {feature_value}")
                contribution_col.metric("SHAP Contribution", f"{contribution:+.4f}")
                if contribution > 0:
                    direction_col.success(
                        f"↑ Raises the chance of {predicted_outcome} ({percentage_points:+.2f} percentage points)"
                    )
                elif contribution < 0:
                    direction_col.error(
                        f"↓ Lowers the chance of {predicted_outcome} ({percentage_points:+.2f} percentage points)"
                    )
                else:
                    direction_col.info("→ No change")
