from django.db import models


class AuditLog(models.Model):
    """Append-only. A trigger rejects changes, and each row's hash covers the row before it."""

    seq = models.BigAutoField(primary_key=True)
    created_at = models.DateTimeField()
    # Plain values, not foreign keys, so that a row outlives the account it mentions.
    actor_id = models.UUIDField(null=True)
    actor_name = models.CharField(max_length=150, blank=True)
    ip_address = models.GenericIPAddressField(null=True)
    action = models.CharField(max_length=80)
    object_type = models.CharField(max_length=80, blank=True)
    object_id = models.CharField(max_length=80, blank=True)
    success = models.BooleanField(default=True)
    detail = models.JSONField(default=dict)
    prev_hash = models.CharField(max_length=64)
    hash = models.CharField(max_length=64)

    class Meta:
        ordering = ["-seq"]
        indexes = [
            models.Index(fields=["action", "-seq"]),
            models.Index(fields=["actor_id", "-seq"]),
            models.Index(fields=["-created_at"]),
        ]

    def __str__(self):
        return f"{self.seq} {self.action}"
