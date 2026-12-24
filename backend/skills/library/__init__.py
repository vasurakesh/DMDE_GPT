"""The skills that come with DMDEGPT. The migrate step puts them into the database."""

from pathlib import Path

from django.db import transaction

FOLDER = Path(__file__).parent


def load(name: str):
    """A skill from the code of this release."""
    from skills import package as packages

    folder = FOLDER / name
    package = packages.parse((folder / "SKILL.md").read_text(encoding="utf-8"))
    package.files = {
        path.relative_to(folder).as_posix(): path.read_bytes()
        for path in sorted(folder.rglob("*"))
        if path.is_file() and path.name != "SKILL.md" and "__pycache__" not in path.parts
    }
    return package


def sync_library(**_kwargs):
    """Add new ones, and a new version of those that changed with this release."""
    from skills import package as packages
    from skills import service
    from skills.models import Skill, SkillVersion

    present = set()
    for folder in sorted(path for path in FOLDER.iterdir() if (path / "SKILL.md").is_file()):
        package = load(folder.name)
        data = packages.write(package)
        present.add(package.name)
        with transaction.atomic():
            category = package.metadata.get("category", Skill.Category.OTHER)
            skill, _ = Skill.objects.update_or_create(
                owner=None, name=package.name, defaults={"category": category, "deleted_at": None}
            )
            if skill.approved and skill.approved.sha256 == packages.fingerprint(data):
                continue
            skill.approved = service._add_version(
                skill,
                package,
                data,
                origin=SkillVersion.Origin.BUILTIN,
                status=SkillVersion.Status.APPROVED,
                user=None,
            )
            skill.save(update_fields=["approved", "updated_at"])
    gone = Skill.objects.filter(owner=None, deleted_at=None).exclude(name__in=present)
    gone.update(is_enabled=False)
