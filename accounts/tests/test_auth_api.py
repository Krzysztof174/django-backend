from django.contrib.auth import get_user_model
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from accounts.roles import MEMBERS

User = get_user_model()

PASSWORD = "Reading-Room-2026"


class JwtAuthenticationTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = User.objects.create_user(username="anna", password=PASSWORD)

    def obtain_tokens(self, password: str = PASSWORD):
        return self.client.post(
            reverse("token_obtain_pair"),
            {"username": "anna", "password": password},
        )

    def test_obtain_returns_access_and_refresh_tokens(self):
        response = self.obtain_tokens()

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn("access", response.data)
        self.assertIn("refresh", response.data)

    def test_obtain_with_wrong_password_returns_401(self):
        response = self.obtain_tokens(password="wrong")

        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_refresh_returns_new_access_token(self):
        refresh = self.obtain_tokens().data["refresh"]

        response = self.client.post(
            reverse("token_refresh"), {"refresh": refresh}
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn("access", response.data)

    def test_refresh_with_invalid_token_returns_401(self):
        response = self.client.post(
            reverse("token_refresh"), {"refresh": "not-a-token"}
        )

        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_bearer_access_token_authenticates_requests(self):
        access = self.obtain_tokens().data["access"]
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {access}")

        response = self.client.get(reverse("loan-mine"))

        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_request_without_token_returns_401(self):
        response = self.client.get(reverse("loan-mine"))

        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_request_with_invalid_token_returns_401(self):
        self.client.credentials(HTTP_AUTHORIZATION="Bearer broken")

        response = self.client.get(reverse("loan-mine"))

        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)


class RegisterApiTests(APITestCase):
    def register(self, **overrides):
        data = {
            "username": "newreader",
            "email": "reader@example.com",
            "password": PASSWORD,
            "password_confirm": PASSWORD,
        } | overrides
        return self.client.post(reverse("register"), data)

    def test_registration_creates_member_who_can_log_in(self):
        response = self.register()

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertNotIn("password", response.data)
        user = User.objects.get(username="newreader")
        self.assertTrue(user.groups.filter(name=MEMBERS).exists())
        token_response = self.client.post(
            reverse("token_obtain_pair"),
            {"username": "newreader", "password": PASSWORD},
        )
        self.assertEqual(token_response.status_code, status.HTTP_200_OK)

    def test_invalid_registration_returns_400(self):
        response = self.register(password_confirm="Something-Else-1")

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("password_confirm", response.data)
