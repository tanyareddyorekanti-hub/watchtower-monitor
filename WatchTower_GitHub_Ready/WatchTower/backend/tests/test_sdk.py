import json
import sys
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "sdk" / "python"))
from watchtower import WatchTowerClient, WatchTowerMiddleware


class Response:
    def read(self):
        return b"{}"


def test_sdk_client_posts_structured_batch():
    with patch("urllib.request.urlopen", return_value=Response()) as mocked:
        client = WatchTowerClient("http://watchtower.local", "secret", service="unit-service", batch_size=1)
        client.info("SDK test message", duration_ms=12.5, status_code=200)
        client.close()
        assert mocked.called
        request = mocked.call_args.args[0]
        assert request.full_url == "http://watchtower.local/api/v1/events/bulk"
        assert request.get_header("X-api-key") == "secret"
        payload = json.loads(request.data)
        assert len(payload) == 1
        assert payload[0]["service"] == "unit-service"
        assert payload[0]["message"] == "SDK test message"
        assert payload[0]["duration_ms"] == 12.5


def test_asgi_middleware_captures_response_status_and_path():
    captured = []
    class FakeClient:
        def capture(self, level, message, **fields):
            captured.append((level, message, fields))
        def error(self, message, **fields):
            captured.append(("error", message, fields))

    async def downstream(scope, receive, send):
        await send({"type": "http.response.start", "status": 201, "headers": []})
        await send({"type": "http.response.body", "body": b"ok"})

    async def run():
        middleware = WatchTowerMiddleware(downstream, FakeClient())
        sent = []
        async def send(message): sent.append(message)
        await middleware({"type": "http", "path": "/orders", "method": "POST"}, lambda: None, send)
        return sent

    import asyncio
    sent = asyncio.run(run())
    assert sent[0]["status"] == 201
    assert captured[0][0] == "info"
    assert captured[0][2]["status_code"] == 201
    assert captured[0][2]["path"] == "/orders"


def test_sdk_flush_sends_partial_batch_before_close():
    with patch("urllib.request.urlopen", return_value=Response()) as mocked:
        client = WatchTowerClient("http://watchtower.local", "secret", service="flush-service", batch_size=20, flush_interval=60)
        client.info("flush this immediately")
        client.flush()
        assert mocked.call_count == 1
        client.close()
        assert mocked.call_count == 1
