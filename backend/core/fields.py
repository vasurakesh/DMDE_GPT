from rest_framework import serializers


class VisibleProjectField(serializers.PrimaryKeyRelatedField):
    """A project that the person asking is a member of. Any other does not exist for them."""

    def __init__(self, **options):
        from projects.models import Project

        if not options.get("read_only"):
            options.setdefault("queryset", Project.objects.all())
        super().__init__(**options)

    def get_queryset(self):
        return super().get_queryset().visible_to(self.context["request"].user)
