import re

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from rest_framework import serializers

from accounts.models import Profile, phone_validator
from accounts.roles import MEMBERS
from common.serializers import ensure_unique_ignoring_case

User = get_user_model()

PHONE_SEPARATORS = re.compile(r"[\s\-()]")


class ProfileSerializer(serializers.ModelSerializer):
    username = serializers.CharField(source="user.username", read_only=True)
    phone = serializers.CharField(
        max_length=24, required=False, allow_blank=True
    )
    active_loans = serializers.SerializerMethodField()

    class Meta:
        model = Profile
        fields = ["id", "username", "phone", "max_loans", "active_loans"]

    def get_active_loans(self, profile: Profile) -> int:
        return profile.user.loans.active().count()

    def validate_phone(self, phone: str) -> str:
        normalized = PHONE_SEPARATORS.sub("", phone)
        if normalized:
            phone_validator(normalized)
        return normalized

    def validate_max_loans(self, max_loans: int) -> int:
        if self.instance is None:
            return max_loans
        active_loans = self.get_active_loans(self.instance)
        if max_loans < active_loans:
            raise serializers.ValidationError(
                "Loan limit cannot be lower than the number of active "
                f"loans ({active_loans})."
            )
        return max_loans


class MemberProfileSerializer(ProfileSerializer):
    class Meta(ProfileSerializer.Meta):
        read_only_fields = ["max_loans"]


class RegisterSerializer(serializers.ModelSerializer):
    password = serializers.CharField(
        write_only=True,
        trim_whitespace=False,
        style={"input_type": "password"},
    )
    password_confirm = serializers.CharField(
        write_only=True,
        trim_whitespace=False,
        style={"input_type": "password"},
    )

    class Meta:
        model = User
        fields = ["id", "username", "email", "password", "password_confirm"]
        extra_kwargs = {"email": {"required": True, "allow_blank": False}}

    def validate_email(self, email: str) -> str:
        return ensure_unique_ignoring_case(
            User.objects.all(),
            "email",
            User.objects.normalize_email(email),
            None,
            "A user with this email already exists.",
        )

    def validate(self, attrs: dict) -> dict:
        if attrs["password"] != attrs.pop("password_confirm"):
            raise serializers.ValidationError(
                {"password_confirm": "Passwords do not match."}
            )
        candidate = User(username=attrs["username"], email=attrs["email"])
        try:
            validate_password(attrs["password"], user=candidate)
        except DjangoValidationError as exc:
            raise serializers.ValidationError(
                {"password": list(exc.messages)}
            ) from exc
        return attrs

    @transaction.atomic
    def create(self, validated_data: dict) -> User:
        user = User.objects.create_user(**validated_data)
        user.groups.add(Group.objects.get(name=MEMBERS))
        return user
