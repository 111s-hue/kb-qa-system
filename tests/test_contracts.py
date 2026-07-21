import json

import app.models  # noqa: F401
from app.core.database import Base
from app.main import app
from app.services.chat import public_stream_error, sse, usage_with_estimated_cost


def test_all_mvp_tables_are_registered():
    assert set(Base.metadata.tables) == {
        "users",
        "documents",
        "chunks",
        "conversations",
        "messages",
        "feedback",
        "citation_clicks",
    }


def test_openapi_contains_required_routes():
    paths = app.openapi()["paths"]
    assert "/api/documents" in paths
    assert "/api/conversations/{conversation_id}/messages" in paths
    assert "/api/messages/{message_id}/feedback" in paths
    assert "/api/feedback" in paths
    assert "/api/feedback/summary" in paths
    assert "/api/health/ready" in paths


def test_feedback_contract_returns_persisted_selection():
    schema = app.openapi()
    message_properties = schema["components"]["schemas"]["MessageRead"]["properties"]
    assert "feedback_rating" in message_properties
    assert "feedback_comment" in message_properties

    response_schema = schema["paths"]["/api/messages/{message_id}/feedback"]["put"][
        "responses"
    ]["200"]["content"]["application/json"]["schema"]
    assert response_schema["$ref"].endswith("/FeedbackRead")

    admin_item_properties = schema["components"]["schemas"]["FeedbackAdminRead"][
        "properties"
    ]
    assert {"username", "rating", "question", "answer", "comment"}.issubset(
        admin_item_properties
    )


def test_sse_event_is_valid_utf8_json_frame():
    frame = sse("token", {"text": "中文"})
    assert frame.startswith("event: token\n")
    assert frame.endswith("\n\n")
    payload = frame.split("data: ", 1)[1].strip()
    assert json.loads(payload) == {"text": "中文"}


def test_usage_cost_is_persistable(monkeypatch):
    from app.services import chat

    settings = chat.get_settings()
    monkeypatch.setattr(settings, "llm_input_cny_per_million_tokens", 1.0)
    monkeypatch.setattr(settings, "llm_output_cny_per_million_tokens", 2.0)
    usage = usage_with_estimated_cost(
        {"prompt_tokens": 1_000_000, "completion_tokens": 500_000}
    )
    assert usage is not None
    assert usage["estimated_cost_cny"] == 2.0


def test_embedding_balance_error_is_actionable_and_does_not_expose_key():
    message = public_stream_error(
        RuntimeError("Sorry, your account balance is insufficient"), "embedding"
    )
    assert "SiliconFlow Embedding" in message
    assert "余额不足" in message
    assert "API Key" in message
