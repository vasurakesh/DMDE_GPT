from django.core.management.base import BaseCommand, CommandError

from agents import sandbox


class Command(BaseCommand):
    help = (
        "Run a small script in the sandbox, to show that everything between here and there works."
    )

    def handle(self, *args, **options):
        try:
            runtime = sandbox.health()["runtime"]
            done = sandbox.run({"check.py": b"print(6 * 7)"}, "check.py", [], "", {})
        except sandbox.SandboxUnavailable as error:
            raise CommandError(str(error)) from error
        if (done.exit_code, done.output) != (0, "42\n"):
            raise CommandError(f"The test script did not work: {done.stopped or done.output}")
        self.stdout.write(f"The sandbox works ({runtime}, {done.duration_ms} ms).")
