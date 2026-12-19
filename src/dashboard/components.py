"""Reusable Streamlit presentation helpers."""
from __future__ import annotations

from collections.abc import Mapping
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
            color: #182230 !important;
            -webkit-text-fill-color: #182230 !important;
            opacity: 1 !important;
        }
        [data-testid="stSelectbox"] [data-baseweb="select"] > div > div > div:first-child {
            color: #182230 !important;
            -webkit-text-fill-color: #182230 !important;
        }
        [data-testid="stSelectbox"] [role="option"],
        [data-testid="stSelectbox"] [role="listbox"] *,
        [data-testid="stSelectboxVirtualDropdown"] * {
            color: #182230 !important;
            -webkit-text-fill-color: #182230 !important;
        }

        [data-testid="stSelectbox"] input::placeholder,
        [data-testid="stTextInput"] input::placeholder {
            color: #64748b !important;
            -webkit-text-fill-color: #64748b !important;
            -webkit-text-stroke: 0 !important;
            text-shadow: none !important;
            opacity: 1 !important;
        }

        [data-testid="stTextInput"] label, [data-testid="stSelectbox"] label,
        [data-testid="stTextInput"] label *, [data-testid="stSelectbox"] label * { color: #182230 !important; }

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
        font=dict(family="Arial, sans-serif", size=13, color="#172c4a"),
        title_font=dict(family="Arial, sans-serif", size=18, color="#172c4a"),
        legend=dict(font=dict(color="#172c4a", size=12), title_font=dict(color="#172c4a", size=12)),
        hoverlabel=dict(bgcolor="#ffffff", font=dict(color="#172c4a")),
    )
    fig.update_traces(textfont=dict(color="#172c4a", size=13))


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
    fig.update_xaxes(title_font=dict(color="#172c4a"), tickfont=dict(color="#172c4a"), linecolor="#aebdcd")
    fig.update_yaxes(rangemode="tozero", gridcolor="#e1e8f0", title_font=dict(color="#172c4a"), tickfont=dict(color="#172c4a"), linecolor="#aebdcd")
    _apply_chart_contrast(fig)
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









