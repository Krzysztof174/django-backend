from django.contrib.auth.models import AbstractBaseUser, AnonymousUser
from rest_framework.permissions import SAFE_METHODS, BasePermission

from accounts.roles import LIBRARIANS


def is_librarian(user: AbstractBaseUser | AnonymousUser) -> bool:
    if not user.is_authenticated:
        return False
    return user.is_superuser or user.groups.filter(name=LIBRARIANS).exists()


class IsLibrarian(BasePermission):
    message = "Only librarians can perform this action."

    def has_permission(self, request, view) -> bool:
        return is_librarian(request.user)


class IsLibrarianOrReadOnly(BasePermission):
    message = "Only librarians can modify the catalog."

    def has_permission(self, request, view) -> bool:
        return request.method in SAFE_METHODS or is_librarian(request.user)


class IsOwnerOrLibrarian(BasePermission):
    message = "You can only access your own records."

    def has_object_permission(self, request, view, obj) -> bool:
        owner = getattr(obj, view.owner_field)
        return owner == request.user or is_librarian(request.user)
