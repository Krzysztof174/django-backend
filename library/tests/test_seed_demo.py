from io import StringIO

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import TestCase

from accounts.permissions import is_librarian
from library.models import Book, Copy, Loan
from library.serializers import isbn13_check_digit

User = get_user_model()


class SeedDemoCommandTests(TestCase):
    def seed(self) -> None:
        call_command("seed_demo", password="Demo-Pass-2026", stdout=StringIO())

    def test_seed_creates_demo_data(self):
        self.seed()

        self.assertTrue(is_librarian(User.objects.get(username="librarian")))
        self.assertFalse(is_librarian(User.objects.get(username="member")))
        self.assertEqual(Book.objects.count(), 6)
        self.assertEqual(Copy.objects.count(), 9)
        self.assertEqual(Loan.objects.active().count(), 2)
        self.assertEqual(Loan.objects.overdue().count(), 1)

    def test_seeded_isbns_have_valid_check_digits(self):
        self.seed()

        for isbn in Book.objects.values_list("isbn", flat=True):
            self.assertEqual(isbn13_check_digit(isbn[:12]), int(isbn[12]))

    def test_seed_is_idempotent(self):
        self.seed()
        self.seed()

        self.assertEqual(Book.objects.count(), 6)
        self.assertEqual(Loan.objects.count(), 2)
        member = User.objects.get(username="member")
        self.assertTrue(member.check_password("Demo-Pass-2026"))
