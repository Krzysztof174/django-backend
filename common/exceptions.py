from django.core.exceptions import ValidationError as DjangoValidationError
from django.db.models import ProtectedError
from rest_framework import status
from rest_framework.exceptions import APIException, ValidationError
from rest_framework.serializers import as_serializer_error
from rest_framework.views import exception_handler as drf_exception_handler


class ResourceInUse(APIException):
    status_code = status.HTTP_409_CONFLICT
    default_detail = "This resource is referenced by other records."
    default_code = "resource_in_use"


def exception_handler(exc, context):
    if isinstance(exc, DjangoValidationError):
        exc = ValidationError(as_serializer_error(exc))
    elif isinstance(exc, ProtectedError):
        exc = ResourceInUse()
    return drf_exception_handler(exc, context)
