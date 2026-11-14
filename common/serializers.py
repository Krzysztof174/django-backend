from typing import Any

from django.db.models import Model, QuerySet
from rest_framework import serializers


def ensure_unique_ignoring_case(
    queryset: QuerySet,
    field_name: str,
    value: str,
    instance: Model | None,
    message: str,
) -> str:
    duplicates = queryset.filter(**{f"{field_name}__iexact": value})
    if instance is not None:
        duplicates = duplicates.exclude(pk=instance.pk)
    if duplicates.exists():
        raise serializers.ValidationError(message)
    return value


class InstanceFallbackMixin:
    def resolve(self, attrs: dict[str, Any], name: str) -> Any:
        if name in attrs:
            return attrs[name]
        return getattr(self.instance, name, None)
