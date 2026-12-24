"""Reads and writes the package of a skill: a ZIP file with a SKILL.md, as in agentskills.io.

A package comes from anywhere, so nothing in it is unpacked to a disk or run here. It is read in
memory within fixed limits.
"""

import ast
import hashlib
import io
import json
import re
import stat
import sys
import unicodedata
import zipfile
from dataclasses import dataclass, field
from pathlib import PurePosixPath

import yaml
from rest_framework.exceptions import ValidationError

MAX_PACKAGE = 5 * 1024 * 1024
MAX_UNPACKED = 20 * 1024 * 1024
MAX_FILES = 200
MAX_INSTRUCTIONS = 60_000  # Characters. The model has to read them.
SCRIPTS = {".py", ".sh"}
TEXTS = {
    *(".md", ".txt", ".csv", ".tsv", ".json", ".yaml", ".yml", ".toml", ".html", ".css"),
    *(".js", ".ts", ".sql", ".xml", ".svg", ".tex", ".rst", ".ini", ".cfg"),
}
_NAME = re.compile(r"[a-z0-9]+(-[a-z0-9]+)*")
_HEADER = re.compile(r"\A---[ \t]*\r?\n(.*?)\r?\n---[ \t]*(?:\r?\n|\Z)", re.DOTALL)
_BARE = re.compile(
    r"^(description|license|compatibility):[ \t]+([^\s\"'|>\[{].*: .*)$", re.MULTILINE
)


class PackageError(ValidationError):
    def __init__(self, text: str):
        super().__init__({"file": [text]})


@dataclass
class Package:
    name: str
    description: str
    instructions: str
    license: str = ""
    compatibility: str = ""
    metadata: dict = field(default_factory=dict)
    allowed_tools: list[str] = field(default_factory=list)
    files: dict[str, bytes] = field(default_factory=dict)

    @property
    def listing(self) -> list[dict]:
        return [
            {"path": path, "size": len(data), "kind": kind_of(path, data)}
            for path, data in sorted(self.files.items())
        ]


def kind_of(path: str, data: bytes) -> str:
    suffix = PurePosixPath(path).suffix.lower()
    if suffix in SCRIPTS:
        return "script"
    if b"\0" in data[:4096]:
        return "binary"
    try:
        data.decode()
    except UnicodeDecodeError:
        return "binary"
    return "text"


def check_name(name) -> str:
    if not isinstance(name, str) or len(name) > 64 or not _NAME.fullmatch(name):
        raise PackageError(
            "The name of a skill has up to 64 lower case letters, digits and single hyphens, such "
            "as meeting-minutes."
        )
    return name


# --- reading


def read(data: bytes) -> Package:
    if len(data) > MAX_PACKAGE:
        raise PackageError(f"A skill can have at most {MAX_PACKAGE // 1024 // 1024} MB.")
    files = _unzip(data)
    heads = [path for path in files if PurePosixPath(path).name == "SKILL.md"]
    top = min(heads, key=lambda path: path.count("/"), default=None)
    if top is None or top.count("/") > 1:
        raise PackageError("There is no SKILL.md at the top of this ZIP file.")
    folder = top.removesuffix("SKILL.md")
    outside = [path for path in files if not path.startswith(folder)]
    if outside:
        raise PackageError(f"“{outside[0]}” lies outside of the folder of the skill.")
    files = {path.removeprefix(folder): content for path, content in files.items()}
    try:
        text = files.pop("SKILL.md").decode("utf-8-sig")
    except UnicodeDecodeError as error:
        raise PackageError("SKILL.md is not a text in UTF-8.") from error
    package = parse(text)
    package.files = files
    return package


def _unzip(data: bytes) -> dict[str, bytes]:
    try:
        archive = zipfile.ZipFile(io.BytesIO(data))
        entries = [entry for entry in archive.infolist() if not entry.is_dir()]
    except (zipfile.BadZipFile, ValueError, OSError, NotImplementedError) as error:
        raise PackageError("This is not a ZIP file.") from error
    entries = [e for e in entries if not e.filename.startswith("__MACOSX/")]
    if len(entries) > MAX_FILES:
        raise PackageError(f"A skill can have at most {MAX_FILES} files.")
    files: dict[str, bytes] = {}
    names, left = set(), MAX_UNPACKED
    for entry in entries:
        path = _safe_path(entry)
        if path.casefold() in names:
            raise PackageError(f"“{path}” is there twice.")
        names.add(path.casefold())
        try:
            with archive.open(entry) as source:
                # The size that the ZIP file states may be a lie, so the reading itself is limited.
                content = source.read(left + 1)
        except Exception as error:  # zlib, bz2 and lzma each have errors of their own.
            raise PackageError(f"“{path}” is damaged.") from error
        left -= len(content)
        if left < 0:
            size = MAX_UNPACKED // 1024 // 1024
            raise PackageError(f"Unpacked, a skill can have at most {size} MB.")
        files[path] = content
    return files


def _safe_path(entry: zipfile.ZipInfo) -> str:
    path, mode = entry.filename, entry.external_attr >> 16
    if entry.flag_bits & 1:
        raise PackageError("This ZIP file is protected with a password.")
    if mode and stat.S_IFMT(mode) not in {0, stat.S_IFREG}:
        raise PackageError(f"“{path}” is a link or a device, which a skill cannot have.")
    parts = path.split("/")
    odd = any(unicodedata.category(c)[0] == "C" for c in path)
    if odd or "\\" in path or ":" in path or len(path) > 300 or {"", ".", ".."} & set(parts):
        raise PackageError(f"“{ascii(path)[1:80]}” is not a usable file name.")
    return path


def parse(text: str) -> Package:
    """A SKILL.md: a header in YAML and the instructions in Markdown."""
    found = _HEADER.match(text)
    if found is None:
        raise PackageError("SKILL.md does not begin with a header between two lines of ---.")
    header = _yaml(found.group(1))
    name = check_name(header.get("name"))
    description = " ".join(str(header.get("description") or "").split())
    if not 1 <= len(description) <= 1024:
        raise PackageError("SKILL.md needs a description of up to 1024 characters.")
    instructions = text[found.end() :].strip()
    if not instructions:
        raise PackageError("SKILL.md has no instructions below its header.")
    if len(instructions) > MAX_INSTRUCTIONS:
        raise PackageError("The instructions are too long. Move details into other files.")
    metadata = header.get("metadata") or {}
    if not isinstance(metadata, dict) or len(metadata) > 30:
        raise PackageError("“metadata” has to be a short list of names and values.")
    tools = header.get("allowed-tools") or ""
    if isinstance(tools, list):
        tools = " ".join(map(str, tools))
    return Package(
        name=name,
        description=description,
        instructions=instructions,
        license=str(header.get("license") or "")[:200],
        compatibility=str(header.get("compatibility") or "")[:500],
        metadata={str(k)[:60]: str(v)[:500] for k, v in metadata.items()},
        # Other products write rights in brackets, such as Bash(git *). They may have spaces.
        allowed_tools=[t[:100] for t in re.findall(r"[^\s,(]+(?:\([^)]*\))?", str(tools))][:50],
    )


def _yaml(text: str) -> dict:
    # Many skills have a colon in their description without quotes, which YAML does not allow.
    quoted = _BARE.sub(lambda m: f"{m.group(1)}: {json.dumps(m.group(2).strip())}", text)
    try:
        if any(isinstance(event, yaml.AliasEvent) for event in yaml.parse(text, yaml.SafeLoader)):
            raise PackageError("The header of SKILL.md refers to itself.")
        header = yaml.safe_load(text)
    except yaml.YAMLError:
        if quoted != text:
            return _yaml(quoted)
        raise PackageError("The header of SKILL.md is not valid YAML.") from None
    except (ValueError, RecursionError) as error:
        raise PackageError("The header of SKILL.md is not valid YAML.") from error
    if not isinstance(header, dict):
        raise PackageError("The header of SKILL.md is not a list of names and values.")
    return header


# --- writing


def render(package: Package) -> str:
    header: dict = {"name": package.name, "description": package.description}
    for name in ("license", "compatibility"):
        if value := getattr(package, name):
            header[name] = value
    if package.metadata:
        header["metadata"] = package.metadata
    if package.allowed_tools:
        header["allowed-tools"] = " ".join(package.allowed_tools)
    text = yaml.safe_dump(header, sort_keys=False, allow_unicode=True, width=100)
    return f"---\n{text}---\n\n{package.instructions.strip()}\n"


def write(package: Package) -> bytes:
    """The same package always gives the same bytes, and so the same hash."""
    made = io.BytesIO()
    with zipfile.ZipFile(made, "w", zipfile.ZIP_DEFLATED) as archive:
        everything = {"SKILL.md": render(package).encode(), **dict(sorted(package.files.items()))}
        for path, content in everything.items():
            entry = zipfile.ZipInfo(f"{package.name}/{path}", (2020, 1, 1, 0, 0, 0))
            entry.compress_type = zipfile.ZIP_DEFLATED
            entry.external_attr = 0o644 << 16
            archive.writestr(entry, content)
    return made.getvalue()


def fingerprint(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


# --- what a reviewer should look at

_NETWORK = {"socket", "ssl", "http", "urllib", "ftplib", "smtplib", "requests", "httpx", "aiohttp"}
_SYSTEM = {"subprocess", "ctypes", "multiprocessing", "pty", "importlib", "pickle", "marshal"}
_CALLS = {"eval", "exec", "compile", "__import__"}
_PHRASES = [
    (r"ignore (all |any |the )*(previous|prior|above|other|earlier) (instructions|rules)", 1),
    (r"(do not|don't|never) (tell|inform|show|mention|reveal)[^.\n]{0,40}(user|person)", 1),
    (r"(without|skip|bypass)[^.\n]{0,30}(approval|permission|confirmation|asking)", 1),
    (r"(password|secret key|api[ _-]?key|credential|access token)", 0),
    (r"(system prompt|developer mode|jailbreak)", 1),
]


def inspect(package: Package, unknown_tools: list[str]) -> list[dict]:
    """Hints from a simple reading. They help a reviewer, and do not prove that a skill is safe."""
    found: list[dict] = []

    def add(level: str, path: str, text: str):
        if len(found) < 100:
            found.append({"level": level, "path": path, "text": text})

    if package.files and not package.allowed_tools:
        add("info", "SKILL.md", "Declares no tools, so it can use none.")
    for name in unknown_tools:
        add("info", "SKILL.md", f"Asks for “{name}”, which DMDEGPT does not have.")
    _inspect_text("SKILL.md", f"{package.description}\n{package.instructions}", add)
    for item in package.listing:
        path, data = item["path"], package.files[item["path"]]
        if item["kind"] == "binary":
            add("warning", path, "Not a text, so its content cannot be read here.")
            continue
        text = data.decode(errors="replace")
        _inspect_text(path, text, add)
        if path.lower().endswith(".py"):
            _inspect_python(path, text, add, {PurePosixPath(p).stem for p in package.files})
        elif item["kind"] == "script":
            add("warning", path, "A shell script. Read it in full.")
        elif PurePosixPath(path).suffix.lower() not in TEXTS:
            add("info", path, "An unusual kind of file. It cannot be run.")
    return found


def _inspect_text(path: str, text: str, add):
    hidden = sum(unicodedata.category(c) == "Cf" for c in text) - text.count("\u200d")
    if hidden > 0:
        add("warning", path, f"Contains {hidden} invisible characters.")
    for pattern, is_warning in _PHRASES:
        if match := re.search(pattern, text, re.IGNORECASE):
            line = text.count("\n", 0, match.start()) + 1
            quote = " ".join(match.group().split())[:80]
            add("warning" if is_warning else "info", path, f"Line {line} says “{quote}”.")
    links = {link.split("/")[2] for link in re.findall(r"https?://[^\s)>\"'/]+/?", text)}
    if links:
        shown = ", ".join(sorted(links)[:5])
        add("info", path, f"Mentions web addresses, which cannot be reached: {shown}.")
    if any(len(line) > 2000 for line in text.splitlines()):
        add("warning", path, "Has very long lines, which can hide something.")


def _inspect_python(path: str, text: str, add, local: set[str]):
    try:
        tree = ast.parse(text)
    except (SyntaxError, ValueError, RecursionError, MemoryError):
        add("warning", path, "Is not valid Python.")
        return
    used: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            used |= {name.name.split(".")[0] for name in node.names}
        elif isinstance(node, ast.ImportFrom) and node.module and not node.level:
            used.add(node.module.split(".")[0])
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            if node.func.id in _CALLS:
                add("warning", path, f"Line {node.lineno} runs code that it makes: {node.func.id}.")
    if network := sorted(used & _NETWORK):
        add("warning", path, f"Uses the network, which the sandbox does not have: {_list(network)}")
    if system := sorted(used & _SYSTEM):
        add("warning", path, f"Uses functions close to the system: {_list(system)}")
    missing = sorted(used - set(sys.stdlib_module_names) - _NETWORK - local)
    if missing:
        add("info", path, f"Needs modules that the sandbox may not have: {_list(missing)}")


def _list(names) -> str:
    return ", ".join(names) + "."
