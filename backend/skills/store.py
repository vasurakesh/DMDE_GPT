"""Packages in the file store, one for each version. Those of DMDEGPT itself are in its code."""

from pathlib import Path

from knowledge.files import root

from . import library
from . import package as packages
from .models import SkillVersion
from .package import Package


class Tampered(Exception):
    """The package is not the one that was reviewed."""


def path_of(version) -> Path:
    return root() / "skills" / f"{version.pk}.zip"


def write(version, data: bytes):
    if version.origin == SkillVersion.Origin.BUILTIN:
        return
    path = path_of(version)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)


def read_bytes(version) -> bytes:
    """The package, if it is still exactly the one that belongs to this version."""
    try:
        if version.origin == SkillVersion.Origin.BUILTIN:
            data = packages.write(library.load(version.skill.name))
        else:
            data = path_of(version).read_bytes()
    except FileNotFoundError as error:
        raise Tampered("The package of this skill is missing.") from error
    if packages.fingerprint(data) != version.sha256:
        raise Tampered("The package of this skill was changed after its review.")
    return data


def read(version) -> Package:
    return packages.read(read_bytes(version))
