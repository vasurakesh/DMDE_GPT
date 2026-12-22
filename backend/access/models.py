from django.db import models

from core.models import BaseModel


class Permission(models.Model):
    code = models.CharField(max_length=60, primary_key=True)
    description = models.CharField(max_length=200)

    def __str__(self):
        return self.code


class Role(BaseModel):
    code = models.SlugField(max_length=40, unique=True)
    name = models.CharField(max_length=80)
    permissions = models.ManyToManyField(Permission, related_name="roles")

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name
