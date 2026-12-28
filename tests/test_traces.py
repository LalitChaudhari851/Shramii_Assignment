"""Exercise the provider adapter and trace checks without sending any requests."""
import json
import socket
from types import SimpleNamespace

import httpx
import langsmith
import pytest
import requests

import run


@pytest.mark.parametrize("hosted", [False, True])
def test_groq_trace_pair(monkeypatch, tmp_path, hosted):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("MODEL_MODE", "live")
    monkeypatch.setenv("MODEL_BASE_URL", "https://api.groq.com/openai/v1")
    monkeypatch.setenv("MODEL_KEY", "offline-test-only")
    monkeypatch.setenv("MODEL_NAME", "openai/gpt-oss-20b")
    monkeypatch.setenv("LANGSMITH_TRACING", str(hosted).lower())
    monkeypatch.setenv("LANGSMITH_API_KEY", "offline-trace-only")
    monkeypatch.setenv("LANGSMITH_ENDPOINT", "https://api.smith.langchain.com")
    model_calls = []
    uploads = []
    saved = {}

    def record_trace(self, request, **kwargs):
        uploads.append((request.method, request.url))
        response = requests.Response()
        response.status_code = 200
        response.request = request
        response.url = request.url
        response._content = b"{}"
        if request.method in ("POST", "PATCH"):
            payload = json.loads(request.body)
            run_id = payload.get("id") or request.url.rsplit("/", 1)[-1]
            saved.setdefault(run_id, {}).update(payload)
        return response

    def read_back(self, run_id):
        data = saved[str(run_id)]
        return SimpleNamespace(name=data["name"], end_time=data["end_time"],
                               outputs=data.get("outputs"), error=data.get("error"))

    def fake_send(self, request, **kwargs):
        assert str(request.url) == "https://api.groq.com/openai/v1/chat/completions"
        assert request.headers["authorization"] == "Bearer offline-test-only"
        body = json.loads(request.content)
        assert body["model"] == "openai/gpt-oss-20b"
        assert "tools" not in body
        fmt = body["response_format"]
        assert fmt["type"] == "json_schema"
        schema = fmt["json_schema"]
        assert schema["strict"] is True
        assert schema["schema"]["additionalProperties"] is False
        assert set(schema["schema"]["required"]) == set(schema["schema"]["properties"])
        name = schema["name"]
        model_calls.append(name)
        fields = {"Details": dict(problem="Washer leaking", landmark="near City Library",
                                  slot="09:00", intent="visit"),
                  "Evidence": dict(source_id="P1")}[name]
        message = dict(role="assistant", content=json.dumps(fields))
        return httpx.Response(200, request=request, json=dict(
            id="chatcmpl-test", model=body["model"], created=1, object="chat.completion",
            choices=[dict(index=0, finish_reason="stop", message=message)]))

    monkeypatch.setattr(httpx.Client, "send", fake_send)
    monkeypatch.setattr(socket, "getaddrinfo", lambda *args, **kwargs: [])
    monkeypatch.setattr(requests.Session, "send", record_trace)
    monkeypatch.setattr(langsmith.Client, "read_run", read_back)
    monkeypatch.setattr(langsmith.Client, "get_run_url", lambda self, run: "private/" + run.name)
    run.traces(True)
    assert model_calls == ["Details", "Evidence"]
    if hosted:
        assert any(method == "POST" and url.endswith("/runs") for method, url in uploads)
        assert any(method == "PATCH" for method, url in uploads)
        assert all("multipart" not in url for _, url in uploads)
    else:
        assert not uploads
    records = json.loads((tmp_path / "local/run-summary.json").read_text(encoding="utf8"))
    outcomes = {r["name"]: r["error"] for r in records}
    assert outcomes["01-confirm-with-price"] is None
    assert "Invalid keypad payload" in outcomes["02-invalid-webhook-array"]


def test_hosted_results_must_match(monkeypatch, capsys):
    names = ["01-confirm-with-price", "02-invalid-webhook-array"]
    roots = [{"name": name, "id": i} for i, name in enumerate(names)]
    runs = [SimpleNamespace(name=name, error=None, end_time=1,
                            outputs={"code": "confirmed", "source": "P1"}) for name in names]
    client = SimpleNamespace(read_run=lambda i: runs[i], get_run_url=lambda run: "private/" + run.name)
    with pytest.raises(SystemExit, match="Unexpected hosted result"):
        run.verify_uploads(roots, client)
    runs[1].error = "TypeError: Invalid keypad payload"
    run.verify_uploads(roots, client)
    assert "private/02-invalid-webhook-array" in capsys.readouterr().out


def test_faq_failure_is_diagnosed_without_response_body(monkeypatch, capsys):
    from agent import language

    def fail_faq(schema, instruction, text):
        if schema is language.Details:
            return schema(problem="Washer leaking", landmark="City Library", slot="09:00", intent="visit")
        error = RuntimeError("private provider response")
        error.status_code = 429
        raise error

    monkeypatch.setattr(language, "ask", fail_faq)
    with pytest.raises(SystemExit) as exc:
        run.traces(True)
    assert "FAQ evidence selection: RuntimeError (HTTP 429)" in str(exc.value)
    assert "private provider response" not in str(exc.value) + capsys.readouterr().out
