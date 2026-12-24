from datetime import timedelta

from celery import shared_task
from django.conf import settings
from django.utils import timezone

from knowledge.files import root

from .models import Skill, SkillVersion


@shared_task
def purge_deleted():
    """Erase skills that were deleted long ago, and packages that belong to nothing."""
    before = timezone.now() - timedelta(days=settings.DELETED_ARTIFACT_DAYS)
    Skill.objects.filter(deleted_at__lt=before).delete()
    folder = root() / "skills"
    if not folder.is_dir():
        return
    kept = {str(pk) for pk in SkillVersion.objects.values_list("pk", flat=True)}
    for path in folder.glob("*.zip"):
        # An import writes its file before its row can be seen, so young ones are left alone.
        is_old = path.stat().st_mtime < (timezone.now() - timedelta(days=1)).timestamp()
        if path.stem not in kept and is_old:
            path.unlink(missing_ok=True)
