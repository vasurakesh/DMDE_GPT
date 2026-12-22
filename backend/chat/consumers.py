import asyncio
from urllib.parse import parse_qs

from channels.db import database_sync_to_async
from channels.generic.websocket import AsyncJsonWebsocketConsumer

from core import valkey

from . import streams
from .models import Conversation, Message
from .serializers import MessageSerializer

NOT_ALLOWED = 4404
_POLL_MS = 15_000


class MessageStreamConsumer(AsyncJsonWebsocketConsumer):
    """Sends one answer to the browser as it is written.

    A browser that reconnects passes the last entry it saw as ?after=, and misses nothing.
    """

    relay = None

    async def connect(self):
        await self.accept()
        self.message_id = self.scope["url_route"]["kwargs"]["message_id"]
        snapshot = await self._load()
        if snapshot is None:
            await self.close(code=NOT_ALLOWED)
            return
        self.relay = asyncio.create_task(self._relay(snapshot))

    async def disconnect(self, code):
        if self.relay:
            self.relay.cancel()

    async def _relay(self, snapshot):
        after = parse_qs(self.scope["query_string"].decode()).get("after", ["0"])[0]
        client = valkey.async_client()
        try:
            while snapshot["status"] in Message.ACTIVE:
                reply = await client.xread(
                    {streams.output_key(self.message_id): after}, block=_POLL_MS, count=200
                )
                for entry_id, fields in reply[0][1] if reply else []:
                    after = entry_id
                    if fields["type"] in streams.TERMINAL:
                        break
                    await self.send_json(streams.decode(entry_id, fields))
                else:
                    if not reply:
                        # Nothing for a while: check access again, and whether it has ended.
                        snapshot = await self._load()
                        if snapshot is None:
                            await self.close(code=NOT_ALLOWED)
                            return
                        await self.send_json({"type": "ping"})
                    continue
                break
            # The stored message is the final word, whatever the browser missed on the way.
            await self.send_json({"type": "final", "message": await self._load()})
            await self.close()
        finally:
            await client.aclose()

    @database_sync_to_async
    def _load(self):
        from accounts.models import User, UserSession

        user = User.objects.filter(pk=self.scope["user"].pk, is_active=True).first()
        key = self.scope["session"].session_key
        if user is None or not UserSession.objects.filter(user=user, session_key=key).exists():
            return None
        if "chat.read" not in user.permission_codes or user.must_change_password:
            return None
        message = (
            Message.objects.select_related("model")
            .filter(pk=self.message_id, conversation__in=Conversation.objects.visible_to(user))
            .first()
        )
        return (
            None
            if message is None
            else dict(MessageSerializer(message).data)
            | {
                "id": str(message.pk),
                "parent": str(message.parent_id),
                "model": str(message.model_id),
            }
        )
