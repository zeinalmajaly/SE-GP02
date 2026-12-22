"""Focused tests for authenticated frontend API calls and outcome charts."""
from __future__ import annotations

from unittest.mock import Mock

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
    client.logout()

    assert len(calls) == 6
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
    assert calls[5][0] == "POST" and calls[5][1].endswith("/auth/logout")


@pytest.mark.parametrize(
    "operation",
    [
        lambda client: client.current_user(),
        lambda client: client.outcome_summary(),
        lambda client: client.list_students(),
        lambda client: client.student_profile("STU0001"),
        lambda client: client.student_prediction_history("STU0001"),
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
