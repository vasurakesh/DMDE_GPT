"""Everything that changes a skill. A version that somebody else made runs only after a review."""

from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied, ValidationError

from access.grants import describe, remove_grants, replace_grants
from access.models import AccessGrant
from audit.service import record
from core.exceptions import Conflict
from projects.service import require

from . import package as packages
from . import store
from .models import SKILL, Skill, SkillExecution, SkillVersion
from .package import Package

Origin, Status = SkillVersion.Origin, SkillVersion.Status
MAX_VERSIONS = 50


def split_tools(names: list[str]) -> tuple[list[str], list[str]]:
    """Those that DMDEGPT has, and the rest."""
    from agents.tools import TOOLS

    known = [name for name in dict.fromkeys(names) if name in TOOLS]
    return known, [name for name in dict.fromkeys(names) if name not in TOOLS]


def _add_version(skill, package: Package, data: bytes, *, origin, status, user) -> SkillVersion:
    known, unknown = split_tools(package.allowed_tools)
    latest = skill.versions.first()
    if latest is not None and latest.number >= MAX_VERSIONS * 100:
        raise Conflict("This skill has too many versions.")
    version = SkillVersion.objects.create(
        skill=skill,
        number=latest.number + 1 if latest else 1,
        origin=origin,
        status=status,
        description=package.description,
        instructions=package.instructions,
        license=package.license,
        compatibility=package.compatibility,
        metadata=package.metadata,
        tools=known,
        unknown_tools=unknown,
        files=package.listing,
        findings=packages.inspect(package, unknown),
        sha256=packages.fingerprint(data),
        created_by=user,
    )
    store.write(version, data)
    return version


def _about(version) -> dict:
    return {"name": version.skill.name, "version": version.number, "sha256": version.sha256}


def _own(user, name: str) -> Skill | None:
    return Skill.objects.select_for_update().filter(owner=user, name=name, deleted_at=None).first()


@transaction.atomic
def install(request, data: bytes, *, category="") -> SkillVersion:
    """Take in a ZIP file. Whoever sends it, it waits for a review and cannot run before."""
    package = packages.read(data)
    skill = _own(request.user, package.name)
    if skill is None:
        wanted = category or package.metadata.get("category", "")
        if wanted not in Skill.Category.values:
            wanted = Skill.Category.OTHER
        skill = Skill.objects.create(name=package.name, owner=request.user, category=wanted)
    version = _add_version(
        skill, package, data, origin=Origin.IMPORTED, status=Status.PENDING, user=request.user
    )
    record("skills.import", request=request, target=skill, detail=_about(version))
    return version


@transaction.atomic
def write(request, skill: Skill | None, values: dict) -> SkillVersion:
    """Make a skill in the browser, or a new version of one. Files of the old version stay."""
    user, name = request.user, packages.check_name(values["name"])
    files: dict[str, bytes] = {}
    if skill is None:
        if _own(user, name) is not None:
            raise ValidationError({"name": ["You have a skill with this name already."]})
        skill = Skill.objects.create(name=name, owner=user, category=values["category"])
        metadata: dict = {}
    else:
        require_owner(user, skill)
        skill = Skill.objects.select_for_update().get(pk=skill.pk)
        if name != skill.name:
            raise ValidationError({"name": ["The name of a skill cannot change. Make a new one."]})
        latest = skill.versions.first()
        files, metadata = store.read(latest).files, dict(latest.metadata)
        skill.category = values["category"]
        skill.save(update_fields=["category", "updated_at"])
    metadata |= {key: values[key] for key in ("inputs", "output") if values.get(key)}
    known, unknown = split_tools(values["tools"])
    if unknown:
        raise ValidationError({"tools": [f"There is no tool “{unknown[0]}”."]})
    draft = Package(
        name=name,
        description=" ".join(values["description"].split()),
        instructions=values["instructions"].strip(),
        metadata={k: v for k, v in metadata.items() if k not in _dropped(values)},
        allowed_tools=known,
        files=files,
    )
    package = packages.parse(packages.render(draft))  # The same checks as for a file.
    package.files = files
    version = _add_version(
        skill,
        package,
        packages.write(package),
        origin=Origin.WRITTEN,
        status=Status.DRAFT,
        user=user,
    )
    record("skills.write", request=request, target=skill, detail=_about(version))
    return version


def _dropped(values) -> set[str]:
    return {key for key in ("inputs", "output") if key in values and not values[key]}


def require_owner(user, skill):
    if skill.owner_id != user.pk:
        raise PermissionDenied("Only the owner of a skill can change it.")


@transaction.atomic
def submit(request, skill) -> SkillVersion:
    require_owner(request.user, skill)
    version = skill.versions.select_for_update().first()
    if version.status != Status.DRAFT:
        raise Conflict("The newest version was submitted already.")
    version.status = Status.PENDING
    version.save(update_fields=["status", "updated_at"])
    record("skills.submit", request=request, target=skill, detail=_about(version))
    return version


@transaction.atomic
def review(request, version, *, approve: bool, sha256: str, note: str = "") -> SkillVersion:
    """The decision counts for the exact package that the reviewer looked at."""
    skill = Skill.objects.select_for_update().get(pk=version.skill_id)
    version = SkillVersion.objects.select_for_update(of=("self",)).get(pk=version.pk)
    if version.status != Status.PENDING:
        raise Conflict("This version does not wait for a review.")
    if sha256 != version.sha256:
        raise Conflict("This is not the package that you looked at. Open it again.")
    try:
        store.read_bytes(version)
    except store.Tampered as error:
        raise Conflict("The stored package was changed. It cannot be approved.") from error
    version.status = Status.APPROVED if approve else Status.REJECTED
    version.reviewed_by, version.reviewed_at = request.user, timezone.now()
    version.review_note = note
    version.save()
    if approve:
        skill.approved = version
        skill.save(update_fields=["approved", "updated_at"])
    record(
        "skills.approve" if approve else "skills.reject",
        request=request,
        target=skill,
        detail=_about(version) | {"note": note},
    )
    return version


@transaction.atomic
def set_enabled(request, skill, is_enabled: bool):
    skill.is_enabled = is_enabled
    skill.save(update_fields=["is_enabled", "updated_at"])
    action = "skills.enable" if is_enabled else "skills.disable"
    record(action, request=request, target=skill, detail={"name": skill.name})


def _require_approved(skill):
    if skill.approved_id is None:
        raise Conflict("A skill can be shared once a reviewer has approved it.")


@transaction.atomic
def set_access(request, skill, grants: list[dict]):
    require_owner(request.user, skill)
    if grants:
        _require_approved(skill)
    # Whoever may use a skill may not change it, so there is only one level.
    grants = [g | {"level": AccessGrant.Level.VIEW} for g in grants]
    replace_grants(SKILL, skill.pk, grants)
    detail = {"name": skill.name, "grants": describe(grants)}
    record("skills.access", request=request, target=skill, detail=detail)


@transaction.atomic
def set_in_project(request, skill, project, is_in: bool):
    """Put a skill into a project, so that its members can use it, or take it out again."""
    require(request.user, project, AccessGrant.Level.EDIT)
    if is_in:
        if not skill.is_builtin:
            require_owner(request.user, skill)
        _require_approved(skill)
        skill.projects.add(project)
    else:
        skill.projects.remove(project)
    detail = {"name": skill.name, "project": str(project.pk), "in_project": is_in}
    record("skills.project", request=request, target=skill, detail=detail)


@transaction.atomic
def delete(request, skill):
    if skill.is_builtin:
        raise Conflict("This skill comes with DMDEGPT. An administrator can turn it off.")
    if skill.owner_id != request.user.pk and "skills.review" not in request.user.permission_codes:
        raise PermissionDenied("Only the owner of a skill can delete it.")
    skill.deleted_at = timezone.now()
    skill.save(update_fields=["deleted_at", "updated_at"])
    skill.projects.clear()
    remove_grants(SKILL, [skill.pk])
    record("skills.delete", request=request, target=skill, detail={"name": skill.name})


def note_use(version, user, run_id, **values):
    SkillExecution.objects.create(
        version=version, user=user, run=run_id, **{"outcome": "done"} | values
    )


# --- suggestions

_SMALL = {
    *("with", "that", "this", "from", "into", "have", "what", "when", "which", "about", "their"),
    *("make", "write", "create", "give", "please", "need", "want", "them", "your", "also", "then"),
    *("skill", "user", "asks", "uses", "used", "using"),
}


def _words(text: str) -> set[str]:
    words = "".join(c if c.isalnum() else " " for c in text.lower()).split()
    return {w.rstrip("s") for w in words if len(w) > 3} - _SMALL


def suggest(user, text: str, *, most: int = 3) -> list[Skill]:
    """Skills whose name or description shares words with the text. No model is asked."""
    asked = _words(text)
    found = []
    for skill in Skill.objects.visible_to(user).select_related("approved"):
        version = skill.version_for(user)
        if version is None:
            continue
        in_name = asked & _words(skill.name.replace("-", " "))
        in_text = asked & _words(version.description)
        score = 3 * len(in_name) + len(in_text - in_name)
        if score >= 3:
            found.append((score, skill.name, skill))
    found.sort(key=lambda item: (-item[0], item[1]))
    return [skill for _, _, skill in found[:most]]
