"""Refuses requests that are too large before any of them is written to the disk."""

import json

FORM_OVERHEAD = 1024 * 1024


class UploadLimit:
    def __init__(self, app, megabytes: int):
        self.app = app
        self.megabytes = megabytes
        self.limit = megabytes * 1024 * 1024 + FORM_OVERHEAD

    async def __call__(self, scope, receive, send):
        headers = dict(scope["headers"])
        size = headers.get(b"content-length")
        if size is None and b"transfer-encoding" in headers:
            await self._refuse(send, 411, "The size of the request is missing.")
        elif size is not None and int(size) > self.limit:
            text = f"The limit is {self.megabytes} MB for a file."
            await self._refuse(send, 413, text)
        else:
            await self.app(scope, receive, send)

    async def _refuse(self, send, status, text):
        body = json.dumps({"detail": text, "code": "too_large", "fields": {"file": [text]}})
        headers = [(b"content-type", b"application/json"), (b"connection", b"close")]
        await send({"type": "http.response.start", "status": status, "headers": headers})
        await send({"type": "http.response.body", "body": body.encode()})
