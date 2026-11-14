from django.contrib.auth import get_user_model
from django.test import TestCase

from accounts.roles import MEMBERS
from accounts.serializers import ProfileSerializer, RegisterSerializer
from library.tests.helpers import (
    LibraryTestCase,
    create_copy,
    create_loan,
    create_member,
)

User = get_user_model()

STRONG_PASSWORD = "Str0ng-Library-Pass!"


class ProfileSerializerTests(LibraryTestCase):
    def update(self, **data) -> ProfileSerializer:
        return ProfileSerializer(self.member.profile, data=data, partial=True)

    def test_phone_separators_are_removed(self):
        serializer = self.update(phone="+48 600-100-200")

        self.assertTrue(serializer.is_valid(), serializer.errors)
        self.assertEqual(serializer.save().phone, "+48600100200")

    def test_invalid_phone_is_rejected(self):
        serializer = self.update(phone="call me")

        self.assertFalse(serializer.is_valid())
        self.assertIn("phone", serializer.errors)

    def test_max_loans_cannot_drop_below_active_loans(self):
        create_loan(self.copy, self.member)
        create_loan(create_copy(self.book, "SOL-2"), self.member)

        serializer = self.update(max_loans=1)

        self.assertFalse(serializer.is_valid())
        self.assertIn("max_loans", serializer.errors)

    def test_representation_counts_active_loans(self):
        create_loan(self.copy, self.member)

        data = ProfileSerializer(self.member.profile).data

        self.assertEqual(data["username"], "anna")
        self.assertEqual(data["active_loans"], 1)


class RegisterSerializerTests(TestCase):
    def register(self, **overrides) -> RegisterSerializer:
        data = {
            "username": "newreader",
            "email": "reader@example.com",
            "password": STRONG_PASSWORD,
            "password_confirm": STRONG_PASSWORD,
        } | overrides
        return RegisterSerializer(data=data)

    def test_valid_registration_creates_member(self):
        serializer = self.register()

        self.assertTrue(serializer.is_valid(), serializer.errors)
        user = serializer.save()
        self.assertTrue(user.check_password(STRONG_PASSWORD))
        self.assertTrue(user.groups.filter(name=MEMBERS).exists())
        self.assertNotIn("password", serializer.data)

    def test_passwords_must_match(self):
        serializer = self.register(password_confirm="Different-Pass-123")

        self.assertFalse(serializer.is_valid())
        self.assertIn("password_confirm", serializer.errors)

    def test_weak_password_is_rejected(self):
        serializer = self.register(password="12345", password_confirm="12345")

        self.assertFalse(serializer.is_valid())
        self.assertIn("password", serializer.errors)

    def test_email_is_unique_ignoring_case(self):
        existing = create_member("existing")
        existing.email = "reader@example.com"
        existing.save()

        serializer = self.register(email="READER@example.com")

        self.assertFalse(serializer.is_valid())
        self.assertIn("email", serializer.errors)

    def test_username_is_unique(self):
        create_member("newreader")

        serializer = self.register()

        self.assertFalse(serializer.is_valid())
        self.assertIn("username", serializer.errors)
