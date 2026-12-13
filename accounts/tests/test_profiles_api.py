from django.urls import reverse
from rest_framework import status

from library.tests.helpers import LibraryTestCase


class ProfileApiTests(LibraryTestCase):
    def profile_url(self, user) -> str:
        return reverse("profile-detail", args=[user.profile.pk])

    def test_unauthenticated_request_returns_401(self):
        response = self.client.get(reverse("profile-list"))

        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_member_lists_only_own_profile(self):
        self.login(self.member)

        response = self.client.get(reverse("profile-list"))

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["count"], 1)
        self.assertEqual(response.data["results"][0]["username"], "anna")

    def test_member_cannot_see_other_profile(self):
        self.login(self.member)

        response = self.client.get(self.profile_url(self.other_member))

        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_member_updates_own_phone(self):
        self.login(self.member)

        response = self.client.patch(
            self.profile_url(self.member), {"phone": "+48 600 100 200"}
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["phone"], "+48600100200")

    def test_member_cannot_change_own_loan_limit(self):
        self.login(self.member)

        response = self.client.patch(
            self.profile_url(self.member), {"max_loans": 10}
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.member.profile.refresh_from_db()
        self.assertEqual(self.member.profile.max_loans, 3)

    def test_librarian_lists_all_profiles(self):
        self.login(self.librarian)

        response = self.client.get(reverse("profile-list"))

        self.assertEqual(response.data["count"], 3)

    def test_librarian_changes_member_loan_limit(self):
        self.login(self.librarian)

        response = self.client.patch(
            self.profile_url(self.member), {"max_loans": 5}
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["max_loans"], 5)

    def test_profiles_cannot_be_created_through_api(self):
        self.login(self.librarian)

        response = self.client.post(reverse("profile-list"), {})

        self.assertEqual(
            response.status_code, status.HTTP_405_METHOD_NOT_ALLOWED
        )
