from django.urls import reverse
from rest_framework import status

from library.tests.helpers import LibraryTestCase, create_loan

ME_URL = reverse("me")


class MeApiTests(LibraryTestCase):
    def test_unauthenticated_request_returns_401(self):
        response = self.client.get(ME_URL)

        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_member_reads_own_profile(self):
        create_loan(self.copy, self.member)
        self.login(self.member)

        response = self.client.get(ME_URL)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["username"], "anna")
        self.assertEqual(response.data["active_loans"], 1)

    def test_member_updates_own_phone(self):
        self.login(self.member)

        response = self.client.patch(ME_URL, {"phone": "600-100-200"})

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.member.profile.refresh_from_db()
        self.assertEqual(self.member.profile.phone, "600100200")

    def test_invalid_phone_returns_400(self):
        self.login(self.member)

        response = self.client.patch(ME_URL, {"phone": "12"})

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("phone", response.data)

    def test_member_cannot_raise_own_loan_limit(self):
        self.login(self.member)

        response = self.client.patch(ME_URL, {"max_loans": 10})

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.member.profile.refresh_from_db()
        self.assertEqual(self.member.profile.max_loans, 3)

    def test_librarian_changes_own_loan_limit(self):
        self.login(self.librarian)

        response = self.client.patch(ME_URL, {"max_loans": 7})

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["max_loans"], 7)
