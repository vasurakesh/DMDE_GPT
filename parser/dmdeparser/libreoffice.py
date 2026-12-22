"""LibreOffice, for old formats and for PDF."""

import subprocess
import tempfile
from pathlib import Path

from .blocks import ParseError

TIMEOUT_SECONDS = 300


def convert(path: Path, target: str, folder: Path) -> Path:
    """LibreOffice opens the file without running macros or following links."""
    with tempfile.TemporaryDirectory() as profile:
        command = [
            "soffice",
            f"-env:UserInstallation=file://{profile}",
            "--headless",
            "--norestore",
            "--safe-mode",
            "--convert-to",
            target,
            "--outdir",
            str(folder),
            str(path),
        ]
        try:
            subprocess.run(command, check=True, capture_output=True, timeout=TIMEOUT_SECONDS)
        except subprocess.TimeoutExpired as error:
            raise ParseError("Converting this file took too long.") from error
        except subprocess.CalledProcessError as error:
            raise ParseError("This Office file could not be opened.") from error
    made = list(folder.glob(f"*.{target}"))
    if not made:
        raise ParseError("This file is damaged or protected with a password.")
    return made[0]
