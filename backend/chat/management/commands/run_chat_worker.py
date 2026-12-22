import asyncio
import signal

from django.core.management.base import BaseCommand

from chat.worker import ChatWorker


class Command(BaseCommand):
    help = "Run the chat worker."

    def handle(self, **options):
        asyncio.run(self._run())

    async def _run(self):
        worker = ChatWorker()
        loop = asyncio.get_running_loop()
        for name in (signal.SIGTERM, signal.SIGINT):
            loop.add_signal_handler(name, worker.stopping.set)
        await worker.run()
