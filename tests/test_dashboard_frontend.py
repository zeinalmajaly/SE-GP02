"""Focused tests for authenticated frontend API calls and outcome charts."""
from __future__ import annotations

from unittest.mock import MagicMock, Mock

import pytest

from src.dashboard import api_client, components


class FakeResponse:
    def __init__(self, payload=None, status_code=200):
        self.ok = status_code < 400
        self.status_code = status_code
        self.content = b"" if status_code == 204 else b"{}"
        self.text = ""
        self._payload = payload or {}

    def json(self):
        return self._payload


def test_all_protected_api_calls_send_bearer_token(monkeypatch):
    calls = []

    def fake_request(method, url, **kwargs):
        calls.append((method, url, kwargs))
        status = 204 if url.endswith("/auth/logout") else 200
        return FakeResponse(status_code=status)

    monkeypatch.setattr(api_client.requests, "request", fake_request)
    client = api_client.APIClient("http://api.test", token="session-token")
    client.current_user()
    client.outcome_summary()
    client.list_students(page=2, page_size=10, search="STU", course="171", outcome="Graduate")
    client.student_profile("STU0001")
    client.student_prediction_history("STU0001")
    client.global_feature_importance("student-outcome-v0.2.0")
    client.logout()

    assert len(calls) == 7
    assert all(call[2]["headers"]["Authorization"] == "Bearer session-token" for call in calls)
    assert calls[1][1].endswith("/dashboard/outcomes")
    assert calls[2][2]["params"] == {
        "page": 2,
        "page_size": 10,
        "search": "STU",
        "course": "171",
        "outcome": "Graduate",
    }
    assert calls[3][1].endswith("/students/STU0001")
    assert calls[4][1].endswith("/students/STU0001/predictions")
    assert calls[5][0] == "GET" and calls[5][1].endswith("/models/student-outcome-v0.2.0/feature-importance")
    assert calls[6][0] == "POST" and calls[6][1].endswith("/auth/logout")


@pytest.mark.parametrize(
    "operation",
    [
        lambda client: client.current_user(),
        lambda client: client.outcome_summary(),
        lambda client: client.list_students(),
        lambda client: client.student_profile("STU0001"),
        lambda client: client.student_prediction_history("STU0001"),
        lambda client: client.global_feature_importance("student-outcome-v0.2.0"),
        lambda client: client.logout(),
    ],
)
def test_protected_api_calls_without_token_are_rejected_locally(monkeypatch, operation):
    request = Mock()
    monkeypatch.setattr(api_client.requests, "request", request)
    with pytest.raises(api_client.APIError) as error:
        operation(api_client.APIClient("http://api.test"))
    assert error.value.status_code == 401
    request.assert_not_called()


def test_login_does_not_require_bearer_token(monkeypatch):
    request = Mock(return_value=FakeResponse({"access_token": "new-token", "user": {}}))
    monkeypatch.setattr(api_client.requests, "request", request)
    result = api_client.APIClient("http://api.test").login("advisor@example.test", "secret")
    assert result["access_token"] == "new-token"
    assert "Authorization" not in request.call_args.kwargs["headers"]


def test_review_and_follow_up_api_calls_use_authenticated_routes(monkeypatch):
    calls = []

    def fake_request(method, url, **kwargs):
        calls.append((method, url, kwargs))
        return FakeResponse({"ok": True})

    monkeypatch.setattr(api_client.requests, "request", fake_request)
    client = api_client.APIClient("http://api.test", token="advisor-token")
    client.accept_prediction("pred-1")
    client.override_prediction("pred-2", "Graduate", "Reviewed evidence")
    client.dismiss_prediction("pred-3", "Insufficient information")
    client.student_follow_up_history("STU0001")
    client.create_follow_up(
        "STU0001",
        assignee_user_id=7,
        action_type="Check-in",
        note="Contact the student",
        due_date="2026-12-31",
        prediction_id="pred-2",
    )
    client.update_follow_up("action-1", status="In progress", note="Contacted")

    assert [call[0] for call in calls] == ["POST", "POST", "POST", "GET", "POST", "PATCH"]
    assert calls[0][1].endswith("/predictions/pred-1/accept")
    assert calls[1][1].endswith("/predictions/pred-2/override")
    assert calls[1][2]["json"] == {
        "override_outcome": "Graduate",
        "reason": "Reviewed evidence",
    }
    assert calls[2][1].endswith("/predictions/pred-3/dismiss")
    assert calls[3][1].endswith("/students/STU0001/follow-ups")
    assert calls[4][2]["json"]["prediction_id"] == "pred-2"
    assert calls[5][1].endswith("/follow-ups/action-1")
    assert calls[5][2]["json"] == {"note": "Contacted", "status": "In progress"}
    assert all(
        call[2]["headers"]["Authorization"] == "Bearer advisor-token"
        for call in calls
    )


def test_review_and_follow_up_api_calls_without_token_are_rejected(monkeypatch):
    request = Mock()
    monkeypatch.setattr(api_client.requests, "request", request)
    client = api_client.APIClient("http://api.test")

    operations = [
        lambda: client.accept_prediction("pred-1"),
        lambda: client.override_prediction("pred-1", "Graduate", "Reason"),
        lambda: client.dismiss_prediction("pred-1", "Reason"),
        lambda: client.student_follow_up_history("STU0001"),
        lambda: client.create_follow_up(
            "STU0001",
            assignee_user_id=7,
            action_type="Check-in",
            note="Contact student",
            due_date="2026-12-31",
        ),
        lambda: client.update_follow_up("action-1", note="Contacted"),
    ]
    for operation in operations:
        with pytest.raises(api_client.APIError) as error:
            operation()
        assert error.value.status_code == 401
    request.assert_not_called()


def test_prediction_review_summary_labels_model_and_human_outcomes_separately(monkeypatch):
    headings = []
    messages = []
    metrics = []
    monkeypatch.setattr(components.st, "markdown", headings.append)
    monkeypatch.setattr(components.st, "info", messages.append)
    monkeypatch.setattr(components.st, "caption", Mock())
    monkeypatch.setattr(components.st, "columns", lambda count: [Mock(metric=lambda *args: metrics.append(args)) for _ in range(count)])

    components.prediction_review_summary({
        "predicted_outcome": "Dropout",
        "review": {
            "action": "Overridden",
            "human_reviewed_outcome": "Graduate",
            "reason": "Reviewed evidence",
        },
    })

    assert headings == ["#### Advisor Review"]
    assert metrics == [
        ("Review action", "Overridden"),
        ("Human-reviewed outcome", "Graduate"),
    ]
    assert not messages


def test_prediction_review_summary_shows_pending_without_changing_model_output(monkeypatch):
    messages = []
    headings = []
    monkeypatch.setattr(components.st, "markdown", headings.append)
    monkeypatch.setattr(components.st, "info", messages.append)

    components.prediction_review_summary({
        "predicted_outcome": "Dropout",
        "review": None,
    })

    assert headings == ["#### Advisor Review"]
    assert messages == [
        "Human review: Pending. The original model prediction is shown above."
    ]


def test_outcome_charts_use_real_counts_and_show_percentages(monkeypatch):
    rendered = []
    monkeypatch.setattr(components.st, "plotly_chart", lambda figure, **kwargs: rendered.append((figure, kwargs)))
    counts = {"Dropout": 2, "Enrolled": 3, "Graduate": 5}

    components.outcome_chart(counts)
    components.outcome_bar_chart(counts)

    donut, donut_kwargs = rendered[0]
    assert list(donut.data[0].values) == [2, 3, 5]
    assert list(donut.data[0].labels) == ["Dropout", "Enrolled", "Graduate"]
    assert donut.data[0].texttemplate == "%{value:,}<br>%{percent}"
    assert donut_kwargs["use_container_width"] is True
    bars, bar_kwargs = rendered[1]
    assert sum(int(value) for trace in bars.data for value in trace.y) == 10
    assert all("Share:" in trace.hovertemplate for trace in bars.data)
    assert bar_kwargs["config"]["responsive"] is True


def test_global_importance_chart_sorts_features_and_uses_requested_axis_label(monkeypatch):
    rendered = []
    monkeypatch.setattr(components.st, "plotly_chart", lambda figure, **kwargs: rendered.append((figure, kwargs)))
    components.global_feature_importance_chart({
        "features": [
            {"feature_name": "Lower importance", "mean_absolute_contribution": 0.02},
            {"feature_name": "Highest importance", "mean_absolute_contribution": 0.12},
        ]
    })

    figure, options = rendered[0]
    assert list(figure.data[0].y) == ["Highest importance", "Lower importance"]
    assert list(figure.data[0].x) == [0.12, 0.02]
    assert figure.layout.title.text == "Global Feature Importance"
    assert figure.layout.xaxis.title.text == "Overall Model Importance (average contribution score)"
    assert options["config"]["responsive"] is True


def test_global_importance_chart_handles_unavailable_data(monkeypatch):
    messages = []
    monkeypatch.setattr(components.st, "info", messages.append)
    components.global_feature_importance_chart({"features": []})
    assert messages == ["Global feature importance is not available for this model yet."]


def test_prediction_explanation_uses_plain_language_groups_and_sorted_factors(monkeypatch):
    headings = []
    captions = []
    infos = []
    columns = []
    monkeypatch.setattr(components.st, "markdown", headings.append)
    monkeypatch.setattr(components.st, "caption", captions.append)
    monkeypatch.setattr(components.st, "info", infos.append)
    monkeypatch.setattr(components.st, "container", lambda **kwargs: MagicMock())

    def make_columns(spec):
        count = len(spec) if isinstance(spec, (list, tuple)) else spec
        created = [Mock() for _ in range(count)]
        columns.extend(created)
        return created

    monkeypatch.setattr(components.st, "columns", make_columns)

    components.prediction_explanation({
        "explanation_factors": [
            {"feature_name": "Smaller increase", "feature_value": 2, "contribution": 0.1},
            {"feature_name": "Decrease", "feature_value": 3, "contribution": -0.5},
            {"feature_name": "Larger increase", "feature_value": 4, "contribution": 0.2},
            {"feature_name": "No change", "feature_value": 0, "contribution": 0.0},
        ]
    })

    assert "### Why This Prediction?" in headings
    assert "#### Model Explanation" in headings
    assert "#### Factors Increasing the Predicted Probability" in headings
    assert "#### Factors Decreasing the Predicted Probability" in headings
    feature_labels = [column.markdown.call_args.args[0] for column in columns if column.markdown.called]
    assert feature_labels == ["**Larger increase**", "**Smaller increase**", "**Decrease**", "**No change**"]
    assert any("tree-path explanation" in caption for caption in captions)
    # EXP-04: Verify the complete non-causation disclaimer.     expected_disclaimer = (         "Neither explanation proves that a feature causes "         "a student to drop out or graduate."     )     assert expected_disclaimer in captions
    assert all(column.metric.call_args.args[0] == "SHAP Contribution" for column in columns if column.metric.called)
    assert any(column.caption.call_args.args[0].startswith("Feature Value:") for column in columns if column.caption.called)
    assert any(column.success.called for column in columns)
    assert any(column.error.called for column in columns)
    assert not infos


def test_prediction_explanation_handles_missing_factors(monkeypatch):
    messages = []
    monkeypatch.setattr(components.st, "info", messages.append)
    monkeypatch.setattr(components.st, "markdown", Mock())
    monkeypatch.setattr(components.st, "caption", Mock())
    components.prediction_explanation({"explanation_factors": []})
    assert messages == ["An explanation is not available for this prediction yet."]
