from django.contrib.auth.models import AbstractBaseUser
from rest_framework import generics, mixins, viewsets
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.serializers import BaseSerializer

from accounts.models import Profile
from accounts.permissions import IsOwnerOrLibrarian, is_librarian
from accounts.serializers import (
    MemberProfileSerializer,
    ProfileSerializer,
    RegisterSerializer,
)


def profile_serializer_class(
    user: AbstractBaseUser,
) -> type[BaseSerializer]:
    if is_librarian(user):
        return ProfileSerializer
    return MemberProfileSerializer


class RegisterView(generics.CreateAPIView):
    serializer_class = RegisterSerializer
    permission_classes = [AllowAny]
    authentication_classes = []


class MeView(generics.RetrieveUpdateAPIView):
    permission_classes = [IsAuthenticated]

    def get_object(self) -> Profile:
        return Profile.objects.select_related("user").get(
            user=self.request.user
        )

    def get_serializer_class(self) -> type[BaseSerializer]:
        return profile_serializer_class(self.request.user)


class ProfileViewSet(
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.UpdateModelMixin,
    viewsets.GenericViewSet,
):
    permission_classes = [IsAuthenticated, IsOwnerOrLibrarian]
    owner_field = "user"
    filterset_fields = ["max_loans"]
    search_fields = ["user__username", "user__email", "phone"]
    ordering_fields = ["user__username", "max_loans"]

    def get_queryset(self):
        queryset = Profile.objects.select_related("user")
        if getattr(self, "swagger_fake_view", False):
            return queryset.none()
        if is_librarian(self.request.user):
            return queryset
        return queryset.filter(user=self.request.user)

    def get_serializer_class(self) -> type[BaseSerializer]:
        return profile_serializer_class(self.request.user)
