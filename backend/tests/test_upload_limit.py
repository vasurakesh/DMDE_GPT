import pytest

from core.upload_limit import FORM_OVERHEAD, UploadLimit


@pytest.mark.parametrize(
    ("headers", "status"),
    [
        ([(b"content-length", str(1024 * 1024 + FORM_OVERHEAD).encode())], 200),
        ([(b"content-length", str(1024 * 1024 + FORM_OVERHEAD + 1).encode())], 413),
        ([(b"transfer-encoding", b"chunked")], 411),
        ([], 200),
    ],
)
async def test_large_requests_are_refused_unread(headers, status):
    sent = []

    async def app(scope, receive, send):
        await send({"type": "http.response.start", "status": 200, "headers": []})

    async def receive():
        raise AssertionError("Nothing may be read.")

    async def send(event):
        sent.append(event)

    await UploadLimit(app, 1)({"type": "http", "headers": headers}, receive, send)
    assert sent[0]["status"] == status
