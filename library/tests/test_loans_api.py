from datetime import timedelta

from django.urls import reverse
from django.utils import timezone
from rest_framework import status

from library.models import MAX_LOAN_DAYS, Copy, Loan
from library.tests.helpers import (
    LibraryTestCase,
    create_copy,
    create_loan,
    create_overdue_loan,
    mark_returned,
)


def borrow_url(copy: Copy) -> str:
    return reverse("copy-borrow", args=[copy.pk])


def return_url(loan: Loan) -> str:
    return reverse("loan-return", args=[loan.pk])


def loan_url(loan: Loan) -> str:
    return reverse("loan-detail", args=[loan.pk])


class BorrowApiTests(LibraryTestCase):
    def test_member_borrows_available_copy(self):
        self.login(self.member)

        response = self.client.post(borrow_url(self.copy))

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data["borrower"], "anna")
        self.copy.refresh_from_db()
        self.assertEqual(self.copy.status, Copy.Status.BORROWED)

    def test_borrow_with_custom_due_date(self):
        self.login(self.member)
        due_date = timezone.localdate() + timedelta(days=7)

        response = self.client.post(
            borrow_url(self.copy), {"due_date": due_date.isoformat()}
        )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data["due_date"], due_date.isoformat())

    def test_due_date_beyond_limit_returns_400(self):
        self.login(self.member)
        due_date = timezone.localdate() + timedelta(days=MAX_LOAN_DAYS + 1)

        response = self.client.post(
            borrow_url(self.copy), {"due_date": due_date.isoformat()}
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("due_date", response.data)

    def test_borrowing_unavailable_copy_returns_400(self):
        create_loan(self.copy, self.other_member)
        self.login(self.member)

        response = self.client.post(borrow_url(self.copy))

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("copy", response.data)

    def test_borrowing_over_loan_limit_returns_400(self):
        self.member.profile.max_loans = 1
        self.member.profile.save()
        create_loan(create_copy(self.book, "SOL-2"), self.member)
        self.login(self.member)

        response = self.client.post(borrow_url(self.copy))

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertFalse(
            Loan.objects.filter(copy=self.copy, borrower=self.member).exists()
        )

    def test_borrowing_with_overdue_loan_returns_400(self):
        create_overdue_loan(create_copy(self.book, "SOL-2"), self.member)
        self.login(self.member)

        response = self.client.post(borrow_url(self.copy))

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_borrowing_missing_copy_returns_404(self):
        self.login(self.member)

        response = self.client.post(reverse("copy-borrow", args=[999]))

        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_unauthenticated_borrow_returns_401(self):
        response = self.client.post(borrow_url(self.copy))

        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_create_loan_binds_current_user(self):
        self.login(self.member)

        response = self.client.post(
            reverse("loan-list"),
            {"copy": self.copy.pk, "borrower": self.other_member.pk},
        )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        loan = Loan.objects.get(pk=response.data["id"])
        self.assertEqual(loan.borrower, self.member)


class LoanAccessTests(LibraryTestCase):
    def setUp(self):
        self.own_loan = create_loan(self.copy, self.member)
        self.foreign_loan = create_loan(
            create_copy(self.book, "SOL-2"), self.other_member
        )

    def test_member_lists_only_own_loans(self):
        self.login(self.member)

        response = self.client.get(reverse("loan-list"))

        ids = [loan["id"] for loan in response.data["results"]]
        self.assertEqual(ids, [self.own_loan.pk])

    def test_librarian_lists_all_loans(self):
        self.login(self.librarian)

        response = self.client.get(reverse("loan-list"))

        self.assertEqual(response.data["count"], 2)

    def test_member_cannot_view_foreign_loan(self):
        self.login(self.member)

        response = self.client.get(loan_url(self.foreign_loan))

        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_librarian_views_any_loan(self):
        self.login(self.librarian)

        response = self.client.get(loan_url(self.foreign_loan))

        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_member_extends_own_loan(self):
        self.login(self.member)
        due_date = timezone.localdate() + timedelta(days=MAX_LOAN_DAYS)

        response = self.client.patch(
            loan_url(self.own_loan), {"due_date": due_date.isoformat()}
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_member_cannot_extend_foreign_loan(self):
        self.login(self.member)

        response = self.client.patch(
            loan_url(self.foreign_loan),
            {"due_date": timezone.localdate().isoformat()},
        )

        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_librarian_filters_overdue_loans(self):
        overdue = create_overdue_loan(
            create_copy(self.book, "SOL-3"), self.member
        )
        self.login(self.librarian)

        response = self.client.get(reverse("loan-list"), {"status": "overdue"})

        ids = [loan["id"] for loan in response.data["results"]]
        self.assertEqual(ids, [overdue.pk])


class ReturnApiTests(LibraryTestCase):
    def setUp(self):
        self.loan = create_loan(self.copy, self.member)

    def test_member_returns_own_loan(self):
        self.login(self.member)

        response = self.client.post(return_url(self.loan))

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIsNotNone(response.data["returned_at"])
        self.copy.refresh_from_db()
        self.assertEqual(self.copy.status, Copy.Status.AVAILABLE)

    def test_returning_twice_returns_400(self):
        mark_returned(self.loan)
        self.login(self.member)

        response = self.client.post(return_url(self.loan))

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_other_member_cannot_return_loan(self):
        self.login(self.other_member)

        response = self.client.post(return_url(self.loan))

        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_librarian_returns_member_loan(self):
        self.login(self.librarian)

        response = self.client.post(return_url(self.loan))

        self.assertEqual(response.status_code, status.HTTP_200_OK)


class LoanDeletionTests(LibraryTestCase):
    def setUp(self):
        self.loan = create_loan(self.copy, self.member)

    def test_member_cannot_delete_loan(self):
        mark_returned(self.loan)
        self.login(self.member)

        response = self.client.delete(loan_url(self.loan))

        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_librarian_cannot_delete_active_loan(self):
        self.login(self.librarian)

        response = self.client.delete(loan_url(self.loan))

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertTrue(Loan.objects.filter(pk=self.loan.pk).exists())

    def test_librarian_deletes_returned_loan(self):
        mark_returned(self.loan)
        self.login(self.librarian)

        response = self.client.delete(loan_url(self.loan))

        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)


class LoanSummaryApiTests(LibraryTestCase):
    def test_summary_of_current_user(self):
        create_loan(self.copy, self.member)
        create_overdue_loan(create_copy(self.book, "SOL-2"), self.member)
        mark_returned(
            create_loan(create_copy(self.book, "SOL-3"), self.member)
        )
        create_loan(create_copy(self.book, "SOL-4"), self.other_member)
        self.login(self.member)

        response = self.client.get(reverse("loan-mine"))

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["active_count"], 2)
        self.assertEqual(response.data["overdue_count"], 1)
        self.assertEqual(response.data["returned_count"], 1)
        self.assertEqual(response.data["remaining"], 1)
        self.assertFalse(response.data["can_borrow"])
        self.assertEqual(len(response.data["active_loans"]), 2)


class StatsApiTests(LibraryTestCase):
    def test_unauthenticated_stats_returns_401(self):
        response = self.client.get(reverse("library-stats"))

        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_member_cannot_view_stats(self):
        self.login(self.member)

        response = self.client.get(reverse("library-stats"))

        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_average_loan_days_is_empty_without_returned_loans(self):
        self.login(self.librarian)

        response = self.client.get(reverse("library-stats"))

        self.assertIsNone(response.data["average_loan_days"])
        self.assertEqual(response.data["total_loan_capacity"], 9)

    def test_average_loan_days_of_returned_loans(self):
        for days, code in ((2, "SOL-2"), (4, "SOL-3")):
            loan = mark_returned(
                create_loan(create_copy(self.book, code), self.member)
            )
            Loan.objects.filter(pk=loan.pk).update(
                borrowed_at=loan.returned_at - timedelta(days=days)
            )
        self.login(self.librarian)

        response = self.client.get(reverse("library-stats"))

        self.assertEqual(response.data["average_loan_days"], 3.0)

    def test_librarian_views_stats(self):
        mark_returned(create_loan(self.copy, self.member))
        create_overdue_loan(create_copy(self.book, "SOL-2"), self.member)
        self.login(self.librarian)

        response = self.client.get(reverse("library-stats"))

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["books"], 1)
        self.assertEqual(
            response.data["copies_by_status"],
            {"available": 1, "borrowed": 1, "withdrawn": 0},
        )
        self.assertEqual(response.data["active_loans"], 1)
        self.assertEqual(response.data["overdue_loans"], 1)
        self.assertEqual(
            response.data["top_borrowed"],
            [{"id": self.book.pk, "title": "Solaris", "loan_count": 2}],
        )
